use std::slice;

/// Copies cropped RGB(A) rows with PNG filter type 0.
///
/// # Safety
///
/// The pointers must be valid for their declared lengths for this call. The
/// destination must be writable, initialized and disjoint from the source.
#[no_mangle]
pub unsafe extern "C" fn sunrise_pack_png_rows_v1(
    source: *const u8,
    source_len: usize,
    destination: *mut u8,
    destination_len: usize,
    source_stride: usize,
    column_offset: usize,
    first_row: usize,
    rows: usize,
    row_bytes: usize,
) -> i32 {
    unsafe {
        pack_rows(
            source,
            source_len,
            destination,
            destination_len,
            source_stride,
            column_offset,
            first_row,
            rows,
            row_bytes,
            false,
        )
    }
}

/// Packs cropped premultiplied RGBA into straight-alpha PNG scanlines.
///
/// # Safety
///
/// The pointers must satisfy the same requirements as the v1 row packer.
#[no_mangle]
pub unsafe extern "C" fn sunrise_pack_rgba_rows_v1(
    source: *const u8,
    source_len: usize,
    destination: *mut u8,
    destination_len: usize,
    source_stride: usize,
    column_offset: usize,
    first_row: usize,
    rows: usize,
    row_bytes: usize,
) -> i32 {
    if !source_stride.is_multiple_of(4)
        || !column_offset.is_multiple_of(4)
        || !row_bytes.is_multiple_of(4)
    {
        return 0;
    }
    unsafe {
        pack_rows(
            source,
            source_len,
            destination,
            destination_len,
            source_stride,
            column_offset,
            first_row,
            rows,
            row_bytes,
            true,
        )
    }
}

#[allow(clippy::too_many_arguments)] // shared checked implementation for both C entry points
unsafe fn pack_rows(
    source: *const u8,
    source_len: usize,
    destination: *mut u8,
    destination_len: usize,
    source_stride: usize,
    column_offset: usize,
    first_row: usize,
    rows: usize,
    row_bytes: usize,
    unpremultiply: bool,
) -> i32 {
    if source.is_null()
        || destination.is_null()
        || source_len > isize::MAX as usize
        || destination_len > isize::MAX as usize
        || rows == 0
        || row_bytes == 0
    {
        return 0;
    }

    let Some(column_end) = column_offset.checked_add(row_bytes) else {
        return 0;
    };
    let Some(source_end) = first_row
        .checked_add(rows - 1)
        .and_then(|last_row| last_row.checked_mul(source_stride))
        .and_then(|offset| offset.checked_add(column_end))
    else {
        return 0;
    };
    let Some(encoded_stride) = row_bytes.checked_add(1) else {
        return 0;
    };
    if column_end > source_stride
        || source_end > source_len
        || encoded_stride.checked_mul(rows) != Some(destination_len)
    {
        return 0;
    }

    // SAFETY: The caller guarantees valid disjoint buffers. All row ranges
    // were checked before either slice is constructed or any byte is written.
    let source = unsafe { slice::from_raw_parts(source, source_len) };
    let destination = unsafe { slice::from_raw_parts_mut(destination, destination_len) };
    let first_byte = first_row * source_stride + column_offset;
    for (row, output) in destination.chunks_exact_mut(encoded_stride).enumerate() {
        let start = first_byte + row * source_stride;
        output[0] = 0;
        let input = &source[start..start + row_bytes];
        if unpremultiply {
            pack_straight_alpha(input, &mut output[1..]);
        } else {
            output[1..].copy_from_slice(input);
        }
    }
    1
}

fn pack_straight_alpha(input: &[u8], output: &mut [u8]) {
    for (pixel, packed) in input
        .as_chunks::<4>()
        .0
        .iter()
        .zip(output.as_chunks_mut::<4>().0)
    {
        let [red, green, blue, alpha] = *pixel;
        if alpha == 0 || alpha == 255 {
            *packed = *pixel;
        } else {
            let expand = |value: u8| ((u16::from(value) * 255) / u16::from(alpha)).min(255) as u8;
            *packed = [expand(red), expand(green), expand(blue), alpha];
        }
    }
}

/// Finds half-open RGB and alpha content bounds in a tightly packed stripe.
///
/// Output slots hold alpha and RGB boxes, then a flag for any alpha below 255.
/// An empty box is represented by four zeros.
///
/// # Safety
///
/// The source must be readable for its declared length and output must point
/// to nine writable, aligned usize values disjoint from the source.
#[no_mangle]
pub unsafe extern "C" fn sunrise_scan_ink_v1(
    source: *const u8,
    source_len: usize,
    width: usize,
    height: usize,
    channels: usize,
    skip_color: u8,
    output: *mut usize,
) -> i32 {
    if source.is_null()
        || output.is_null()
        || width == 0
        || height == 0
        || !matches!(channels, 3 | 4)
        || source_len > isize::MAX as usize
    {
        return 0;
    }
    let Some(stride) = width.checked_mul(channels) else {
        return 0;
    };
    if stride.checked_mul(height) != Some(source_len) {
        return 0;
    }

    // SAFETY: The caller owns the buffers and the input length was validated.
    let source = unsafe { slice::from_raw_parts(source, source_len) };
    let results = unsafe { slice::from_raw_parts_mut(output, 9) };
    let mut partially_clear = false;
    results.fill(0);
    if channels == 4 {
        partially_clear = source
            .as_chunks::<4>()
            .0
            .iter()
            .any(|pixel| pixel[3] != 255);
        results[..4].copy_from_slice(&ink_bounds(source, stride, 4, |pixel| pixel[3] != 0));
        results[8] = usize::from(partially_clear);
    }
    if skip_color == 0 && !partially_clear {
        results[4..8].copy_from_slice(&ink_bounds(source, stride, channels, |pixel| {
            pixel[..3] != [255, 255, 255]
        }));
    }
    1
}

fn ink_bounds(
    source: &[u8],
    stride: usize,
    channels: usize,
    visible: impl Fn(&[u8]) -> bool,
) -> [usize; 4] {
    let mut bounds = [stride / channels, 0, 0, 0];
    for (y, row) in source.chunks_exact(stride).enumerate() {
        let mut pixels = row.chunks_exact(channels);
        if let Some(left) = pixels.position(&visible) {
            let right = pixels
                .rposition(&visible)
                .map_or(left + 1, |last| left + last + 2);
            if bounds[3] == 0 {
                bounds[1] = y;
            }
            bounds[0] = bounds[0].min(left);
            bounds[2] = bounds[2].max(right);
            bounds[3] = y + 1;
        }
    }
    if bounds[3] == 0 {
        return [0; 4];
    }
    bounds
}

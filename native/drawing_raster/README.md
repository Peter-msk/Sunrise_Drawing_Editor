# Drawing Editor Rust 래스터 모듈

대용량 PNG를 저장할 때, 이 모듈은 잘라낼 영역의 RGB·RGBA 행을 복사하고 각 행 앞에 필터 바이트 0을 넣는다. PDF 렌더링, 투명도 변환, 압축, DXF·DWG 처리, 작업 취소는 기존 경로에서 처리한다.

R02는 전체 이미지와 분할 렌더링된 RGB·RGBA 버퍼의 여백 경계도 원본 픽셀에서 직접 탐색한다. 투명 픽셀이 있는 페이지는 알파 경계, 나머지는 흰색과 다른 RGB 픽셀의 경계를 사용한다. 작은 또는 빈 경계는 기존 기준에 따라 전체 페이지로 저장한다.

R03은 대용량 투명 PNG에서 저장 범위의 알파 변환과 필터 0 행 패킹을 한 번에 수행한다. 기존 DLL 또는 DLL 없음 상태에서는 Pillow 변환을 사용한다.

Windows x64에서 Rust 1.88 이상 MSVC 툴체인과 C++ 빌드 도구가 준비되어 있으면 저장소 루트의 CMD에서 실행한다.

```cmd
cargo build --release --locked --manifest-path native\drawing_raster\Cargo.toml --target-dir native\drawing_raster\target
py -3 -m unittest build.test_rust_raster -v
```

기존 Onefile 빌드에서 Rust DLL을 포함해 검증하려면 동일한 CMD 세션에서 다음을 실행한다.

```cmd
set "BUILD_DRAWING_RUST=1"
BUILD_ONEFILE.cmd
```

Onefile 빌드는 동일 세션의 옵션을 물려받은 EXE 자체 점검에서 DLL 로드와 패킹·여백 탐색 결과를 검사한다. 이 옵션을 해제하면 기본 패키징으로 돌아간다. 실행 중 라이브러리가 없거나 호환되지 않으면 기존 Python 패커를 사용한다. 소스 실행은 Cargo 출력 폴더의 라이브러리를 사용한다.

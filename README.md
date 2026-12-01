# Sunrise Drawing Editor

![Sunrise Drawing Editor](assets/app.svg)

## 프로그램 소개

Sunrise Drawing Editor는 환경영향평가, 설계 및 GIS 업무에서 온맵(OnMap) PDF와 CAD 도면의 필요한 레이어·페이지·영역을 선택하여 보고서용 이미지와 지원되는 벡터 형식으로 추출하는 Windows용 프로그램입니다. 원본 도면을 수정하지 않고 반복적인 도면 정리와 출력 작업을 간소화합니다.

- PDF·DXF·DWG 도면 관리 및 레이어 검색·표시 제어
- 레이어 그룹·규칙과 페이지·영역별 조합 및 일괄 추출
- PNG·JPG 출력, 해상도·DPI 설정, 투명 배경 및 흰 여백 제거
- PDF·SVG 및 제한적인 DXF 벡터 추출, 대용량 도면 분할 렌더링
- 원본 보호, 출력 파일 덮어쓰기 방지 및 라이트·다크 테마

Windows 10/11 x64 대상이며, DWG는 ODA File Converter 또는 DWG 지원 LibreCAD의 별도 설치가 필요합니다. PDF 숨김 콘텐츠는 영구 삭제되지 않습니다. DXF 벡터 출력은 지원 객체에 한정됩니다.

## 최신 버전 — v1.7.0 (2026-12-01)

- Rust 기반 래스터 처리로 대용량 PNG의 픽셀 행 패킹과 여백 탐색을 개선했습니다.
- 대용량 투명 PNG는 실제 저장 영역의 픽셀만 변환하도록 개선했습니다.
- 실제 온맵 도엽의 300 DPI 투명 PNG 결과가 이전 처리 경로와 일치함을 확인했습니다.

[Windows 다운로드](https://github.com/Peter-msk/Sunrise_Drawing_Editor/releases/tag/v1.7.0) · [업데이트 안내](notice.txt)

---

Copyright © 2026 Sunrise Group. All rights reserved.

원본 도면의 출처·이용조건 및 외부 라이브러리의 라이선스를 준수해야 합니다. PyMuPDF/MuPDF(AGPLv3 또는 상용), ezdxf(MIT), PySide6/Qt(LGPLv3 또는 상용 등 구성별 조건), Pillow(HPND/Pillow), PyInstaller(GPLv2 및 bootloader exception), 별도 설치되는 LibreCAD(GPLv2)·ODA File Converter(별도 약관)의 배포 조건을 확인해야 합니다. 소스 공개 자체가 자유로운 재배포 허가를 의미하지 않습니다.

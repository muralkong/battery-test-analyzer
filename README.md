# Battery Test Analyzer · 충방전 시험데이터 분석

<!-- generated-demo-preview -->
![실행 결과 미리보기](docs/preview.svg)

**실행 결과:** [예제 보고서](examples/demo/report.html) · **실행/EXE 빌드:** [BUILDING.md](BUILDING.md)

보고서는 저장소를 내려받은 뒤 브라우저로 열면 됩니다. 그림은 포함된 합성 데이터 또는 설계 예제의 실제 계산 결과입니다.
<!-- end-generated-demo-preview -->

충방전 CSV에서 용량·에너지·온도·연속 운전 구간을 계산하여 독립 HTML 보고서와 구조화된 결과를 생성합니다. **전류 부호가 바뀌는 구간의 적분과 불완전한 시험 구간 처리**를 명시적으로 구현했습니다.

## 실행

Python 3.10 이상, 외부 패키지 없음. 프로젝트 폴더에서:

```bash
python app.py --demo --output output
python app.py --input data/sample_cycle.csv --output imported-output
python app.py --input data/sample_cycle.csv --max-gap-s 180 --output filtered-output
python -m unittest discover -s tests -v
```

`output/report.html`을 브라우저에서 여십시오. `summary.json`, `segments.csv`, 분석에 사용한 `input_trace.csv`가 함께 생성됩니다. `--demo` 데이터는 공개용으로 직접 생성한 합성 데이터입니다. 예제 CSV를 입력하면 사용자 입력 파일 모드로 처리되지만 파일의 실제 출처는 여전히 합성 데이터입니다.

## CSV 형식

```csv
time_s,voltage_v,current_a,temperature_c,cycle_id
0,12.0,0.0,25.0,cycle-1
60,12.1,2.0,25.2,cycle-1
```

| 열 | 의미 |
|---|---|
| `time_s` | 시작 기준 초. 0 이상, 파일 전체에서 엄격한 증가. 중복·리셋 불가 |
| `voltage_v` | 측정 경계의 배터리 전압 V. 양수 |
| `current_a` | **양수=충전, 음수=방전** |
| `temperature_c` | 온도 °C |
| `cycle_id` | 선택 열. 없으면 `cycle-1` |

UTF-8 및 UTF-8 BOM을 지원합니다. NaN·무한대·비수치·부족한 열을 오류 처리합니다. 시간 정렬을 임의로 바꾸지 않습니다. 서로 다른 `cycle_id` 사이의 구간은 적분하지 않습니다. `--max-gap-s`를 지정하면 큰 샘플 간격의 구간도 건너뛰며 누락 건수와 적분 시간에 표시합니다. 이 옵션을 지정하지 않으면 같은 cycle 내 샘플 사이를 선형 변화로 가정합니다.

## 계산 방법

각 구간에서 `Ah = (I0 + I1)/2 × Δt/3600`, `Wh = (V0×I0 + V1×I1)/2 × Δt/3600`를 계산하고 충전·방전을 각각 양수로 집계합니다. 전류 부호가 바뀌면 선형 보간으로 0 A 교차 시각과 전압을 구한 뒤 **두 구간으로 나눠** 적분합니다. 따라서 충전·방전량이 서로 상쇄되지 않습니다.

예: 12 V에서 1시간 동안 전류가 -2 A에서 +2 A로 선형 변화하면 방전 0.5 Ah / 6 Wh, 충전 0.5 Ah / 6 Wh입니다.

용량은 선형 전류 모델에서 정확한 사다리꼴 적분입니다. 에너지는 양 끝점 전력을 이용한 사다리꼴 **근사**이며, V와 I가 모두 크게 변하는 긴 구간에서는 오차가 커질 수 있습니다. 작은 샘플 주기와 누락 처리가 중요합니다. 0 A 구간은 rest로 분류하고 연속된 같은 모드 구간을 병합합니다.

## 에너지 비와 왕복효율의 구분

기본 출력은 `관측 방전에너지 / 관측 충전에너지 × 100`인 **관측 에너지 비**입니다. 임의로 자른 로그의 비율을 왕복효율로 표시하지 않습니다. 충전 또는 방전이 없으면 비율은 null입니다.

동등한 초기·종료 SOC, 동일 측정 시스템 경계, 완전한 충방전 구간, 비교 가능한 시험 조건을 외부에서 확인한 경우에만 `--matched-cycle`을 추가해 왕복효율 라벨을 사용하십시오. 프로그램은 CSV만으로 이 조건을 판정하지 못합니다. 건너뛴 간격이나 cycle 경계가 있으면 보수적으로 왕복효율을 null 처리합니다. 전체 로그에 여러 사이클이 있을 때도 이 조건을 일괄 확인해야 합니다.

합성 예제는 충·방전량을 각각 1.9666667 Ah로 맞춘 수치 시나리오입니다. 실제 배터리의 동일 SOC나 물리적 효율을 입증한 데이터가 아닙니다.

## 구현·검증·한계

직접 구현한 부분: CSV 검증, 0 A 교차 분리, 구간 적분·병합, cycle 집계, 누락 시간 표시, 독립 SVG/HTML 보고서. 테스트는 일정 전류 계산·전류 부호 교차·전압 보간·효율 라벨 조건·누락 구간·정지 구간·입력 오류와 예제 용량을 검증합니다.

보고서는 시험 데이터 해석 도구이며 장비 교정이나 배터리 합격 판정을 대체하지 않습니다. 생산품 판단 기준은 이 프로젝트에 임의로 넣지 않았습니다. 온도 평균이나 정격 대비 SOH를 계산하려면 센서 위치·정격 용량·방전 조건 등 추가 정의가 필요합니다.

## 자동 검증과 Windows 실행 파일

`main`에 push하면 [Linux 시험·데모](https://github.com/muralkong/battery-test-analyzer/actions/workflows/test.yml)와 [Windows EXE 빌드](https://github.com/muralkong/battery-test-analyzer/actions/workflows/windows-exe.yml)가 실행됩니다. Windows 워크플로는 단위시험 → EXE 빌드 → EXE 명령줄 데모 실행을 거칩니다. 실제 성공 여부는 해당 Actions 실행 결과에서 확인합니다.

성공한 Windows 실행의 **Artifacts**에서 `battery-test-analyzer-windows` ZIP을 내려받아 전체를 압축 해제하고 `dist/run_demo_windows.bat`을 실행합니다. 결과물 보관 기간은 14일이며, 소스 실행과 직접 재빌드 방법은 [BUILDING.md](BUILDING.md)에 있습니다.

# ============================================================
# 병원 화재정전 복합 상황 대응 체크리스트 어시스턴트 — 상황별·시나리오별 교육용 (가온병원 가상)
# 5조 · 생성형 AI 활용실습 프로젝트 2
#
# 근거 문서 (docs 폴더에 넣기)
#   1) 「의료기관 화재안전 매뉴얼」(보건복지부, 2022)          → 표기 [화재 N쪽]
#   2) 「재난응급의료 비상대응매뉴얼」(보건복지부)              → 표기 [재난응급 N쪽]
#   3) 집중안전점검표_요양시설.txt (집중안전점검 점검표 HWP를 글로 옮긴 것) → 표기 [점검표 소방 19]
#   4) 원문72-73쪽_도표판독메모.txt (화재 매뉴얼의 그림 쪽을 글로 옮긴 것)  → 표기 [화재 73쪽 도표]
#   5) 가온병원_가상_화재정전_대응매뉴얼.pdf (가상 병원, Claude Doc을 PDF로 저장한 것) → 표기 [가상 매뉴얼 N쪽]
#      ② 시나리오 훈련에서 진짜 매뉴얼과 함께 씀
#   ※ 2020 구판은 쓰지 않습니다 (docs에 있어도 건너뜀)
#
# .env 파일: GEMINI_API_KEY=... / SHEET_URL=...(Apps Script 웹 앱 주소, 선택)
# 실행 방법 (Anaconda Prompt):
#   cd C:\GenAI_W12
#   python -m streamlit run app.py
# ============================================================

import csv            # 기록.csv 파일을 쓰고 읽을 때 사용
import os             # 폴더·파일 경로를 다룰 때 사용
import re             # 글자 찾기(쪽수, 점검표 코드 등)에 사용
from collections import Counter  # 가장 많이 나온 값 세기
from datetime import datetime    # 기록에 시각을 남길 때 사용

import pandas as pd     # 표를 만들 때 사용
import streamlit as st  # 웹 화면을 만드는 라이브러리

# ------------------------------------------------------------
# 0. 기본 설정 — 모델 이름은 이 한 줄만 바꾸면 됩니다
#    (503 혼잡이 계속되면 gemini-3.5-flash 로 바꿔 보세요)
# ------------------------------------------------------------
MODEL = "gemini-3.5-flash-lite"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))   # app.py가 있는 폴더
DOCS_DIR = os.path.join(BASE_DIR, "docs")                # 근거 문서 폴더
LOG_PATH = os.path.join(BASE_DIR, "기록.csv")             # 기록 파일

TOTAL_PICK = 12   # AI에게 보낼 조각 수 (항상 넣는 쪽 포함)
MUST_MAX = 6      # 그중 '항상 넣는 쪽'은 최대 6개 (나머지는 검색 점수 순)


# ============================================================
# 1. 부서별 기본 점검표 — 문서에서 사람이 옮겨 적은 것 (AI가 만든 것이 아님)
#    (묶음, 부서, 조건, 할 일, 어떻게, 근거)
#    조건: 상황에 이 조건이 있을 때만 보여 줍니다 (아래 CONDITION_WORDS 참고)
#    팀원이 원문과 대조해 고칠 수 있도록 한 줄에 하나씩 적었습니다
# ============================================================
G_FIRE = "🔥 화재 대응 (자위소방대)"
G_POWER = "⚡ 정전 대응"
G_MCI = "🚑 다수사상자 · 원내 재난 대응"
G_CHECK = "🔧 평소 점검 · 재발방지 (집중안전점검표)"
GROUP_ORDER = [G_FIRE, G_POWER, G_MCI, G_CHECK]

DEPT_TASKS = [
    # ---------------- 화재 매뉴얼 (2022) ----------------
    (G_FIRE, "지휘통제팀", "화재", "지휘 거점 확보", "부대장이 방재센터로 이동해 지휘 개시", "화재 11쪽"),
    (G_FIRE, "지휘통제팀", "화재", "화재상황 모니터링 및 지휘통제", "종합방재실·수신반 등 거점에서 상황 파악", "화재 37쪽"),

    (G_FIRE, "비상연락팀", "화재", "화재 전파", "발신기(비상벨) 작동, 인접 병실에 육성 전파", "화재 33쪽"),
    (G_FIRE, "비상연락팀", "화재", "119 화재신고", "병원 위치 → 화재발생 현황 → 피해현황 순서로 신고", "화재 15, 33쪽"),
    (G_FIRE, "비상연락팀", "화재", "관리실·방재실에 전파", "병원 관리실, 방재실로 신속히 화재 전파", "화재 33쪽"),
    (G_FIRE, "비상연락팀", "화재", "비상방송", "코드레드로 병원 전체 전파 (반드시 2회 이상 반복), 자위소방대 소집", "화재 15, 33쪽"),
    (G_FIRE, "비상연락팀", "화재", "관계기관 상황 전파", "비상연락망으로 입원환자 등에 전파, 유관기관에 통보", "화재 33쪽"),

    (G_FIRE, "초기소화팀", "화재", "초기 진화 가능 여부 확인", "화원 크기·폭발 가능성, 연소 확대 가능성, 실패 시 피난로 확보 여부", "화재 33쪽"),
    (G_FIRE, "초기소화팀", "화재", "소화기로 1차 소화", "안전핀 제거 → 화점에 노즐 조준 → 레버를 움켜쥐고 방사", "화재 16, 34쪽"),
    (G_FIRE, "초기소화팀", "화재", "옥내소화전으로 2차 소화", "소화전함 열고 호스 전개 → 밸브 개방 → 화점에 방수 (노즐을 단단히)", "화재 16, 34쪽"),
    (G_FIRE, "초기소화팀", "화재", "초기 소화 실패 시", "신속히 피난하고 관리실(방재실)로 상황 통보", "화재 33쪽"),

    (G_FIRE, "피난유도팀", "화재", "양방향 분산 피난", "병목이 생기지 않게 양방향으로 분산, 경로가 막히면 대체 경로로", "화재 18, 34쪽"),
    (G_FIRE, "피난유도팀", "화재", "피난 유도원 배치", "구역별 주요 통로(모퉁이), 계단실(전실)·승강장 입구", "화재 34쪽"),
    (G_FIRE, "피난유도팀", "화재", "유도원 식별·장비", "형광조끼·헬멧·ID로 식별, 확성기·유도봉 사용", "화재 34쪽"),
    (G_FIRE, "피난유도팀", "화재", "금지행위 공지", "승강기 탑승 금지, 피난 후 병동 재진입 금지", "화재 17, 36쪽"),
    (G_FIRE, "피난유도팀", "화재", "재해약자 피난보조", "사전 지정된 피난보조자가 보조, 부재 시 현장 상황을 고려해 운영", "화재 34쪽"),
    (G_FIRE, "피난유도팀", "화재", "집결지 업무", "재진입 금지, 입원환자 명부로 실종자 식별, 재배치·후송 필요 환자 파악", "화재 19, 34~35쪽"),
    (G_FIRE, "피난유도팀", "거동", "자력피난 불가 환자", "유도원 + 보조자 도움, 수평 → 수직 재배치 후 추가피난·구조요청", "화재 18쪽"),
    (G_FIRE, "피난유도팀", "거동", "피난이 불가한 경우", "현 위치에서 방호조치(열·연기 차단) 후 구조 대기", "화재 18~19쪽"),
    (G_FIRE, "피난유도팀", "거동", "침상환자 이동 수단 확인", "안전이 확보된 승강기, 재배치 구역·수단 확보 여부", "화재 17쪽"),
    (G_FIRE, "피난유도팀", "산소", "산소공급장치 환자 피난 준비", "이동 가능 여부(Battery back-up) 확인, 이동용 산소탱크 준비", "화재 17쪽"),
    (G_FIRE, "피난유도팀", "산소", "전원 미공급 시", "수동식 인공호흡기(Ambu-bag) 준비", "화재 17쪽"),

    (G_FIRE, "응급구조팀", "화재", "출혈", "직접압박법으로 지혈 (대출혈 시 지혈대)", "화재 20, 35쪽"),
    (G_FIRE, "응급구조팀", "화재", "화상", "흐르는 찬물에 식히고 거즈로 덮음", "화재 20, 35쪽"),
    (G_FIRE, "응급구조팀", "화재", "심정지", "C(가슴압박) → A(기도유지) → B(인공호흡), 자신 없으면 가슴압박만 / AED 사용", "화재 20, 35쪽"),
    (G_FIRE, "응급구조팀", "화재", "응급이송", "전문의료기관 이송이 필요하면 119 구급차로 이송", "화재 35쪽"),

    (G_FIRE, "방호안전팀", "화재", "확산방지", "화재구역의 방화문·방화셔터 폐쇄", "화재 20, 35쪽"),
    (G_FIRE, "방호안전팀", "화재", "공급 차단", "전기·가스·위험물질 공급시설 차단 (메인 밸브)", "화재 20, 35쪽"),
    (G_FIRE, "방호안전팀", "화재", "위험물질 이동", "가연성·폭발성 물질을 화재안전구역으로 이동", "화재 35쪽"),
    (G_FIRE, "방호안전팀", "화재", "비상반출", "중요 의료기록·백업 파일 반출 (사전 지정 인력·품목)", "화재 20, 35쪽"),

    (G_FIRE, "근무자", "야간", "인력이 적을 때 우선순위", "경보전파 → 초기소화활동 → 화재장소에서 환자부터 우선 대피", "화재 44쪽"),
    (G_FIRE, "근무자", "야간", "자동 경보 실패 시", "발신기·비상벨 등 대응요령 확인", "화재 44쪽"),
    (G_FIRE, "근무자", "경보고장", "자동 경보 실패 시", "발신기·비상벨 등 대응요령 확인, 인접 병실 육성 전파", "화재 33, 44쪽"),

    (G_FIRE, "인공신장실", "투석", "투석 중단", "투석기 멈춤 버튼 → 동맥·정맥 needle line과 blood line 클램프", "화재 80, 82쪽"),
    (G_FIRE, "인공신장실", "투석", "blood line 분리", "클램프 사이 연결부를 돌려 분리 후 마개. 불가 시 blood line쪽 클램프 뒤를 절단 (needle쪽 절단 금지)", "화재 80~81쪽"),
    (G_FIRE, "인공신장실", "투석", "바늘은 그대로", "안전한 장소에 이를 때까지 혈관 바늘은 빼지 않음", "화재 81쪽"),
    (G_FIRE, "인공신장실", "투석", "책임자 지휘", "인공신장실 책임자가 필요 시 대피 명령, 거동 가능 환자 먼저 이동", "화재 81쪽"),

    (G_FIRE, "화재 후 복구 (소방대장 지시)", "복구", "전기·가스", "젖은 배선·전열기구 만지지 않기, 전문인력 확인 후 조치, 전력 재개는 복구 완료 후", "화재 24쪽"),
    (G_FIRE, "화재 후 복구 (소방대장 지시)", "복구", "건물 출입", "관계인·조사원 외 진입 금지, 소방대장 허가 후 진입", "화재 24쪽"),
    (G_FIRE, "화재 후 복구 (소방대장 지시)", "복구", "응급조치·의료활동", "소방대장 통제에 따라, 화재현장과 충분히 떨어진 안전한 장소에서", "화재 25쪽"),

    # ---------------- 화재 매뉴얼 부록 2 정전대비 (70~73쪽, 72·73쪽은 그림 판독) ----------------
    (G_POWER, "근무자 · 상황실(방송실)", "정전", "정전 확인 즉시 전파", "근무자 확인 → 즉시 상황실(방송실)에 알려 전체 안내방송, 담당자 연락", "화재 72쪽 도표"),
    (G_POWER, "근무자 · 상황실(방송실)", "정전", "일시정전 안내", "방송실에서 즉시 순간 정전 안내방송", "화재 72쪽 도표"),
    (G_POWER, "근무자 · 상황실(방송실)", "정전", "전화 사용 자제", "문의 전화 폭주 방지 — 안내방송에 유의하고 긴급 상황 시에만 전화", "화재 72쪽"),
    (G_POWER, "(야간)당직 [행정/시설]", "정전", "1분 이내 조치", "피해·복구 현황 파악/보고, 비상발전기 연료 확인/보충, 한전·전기안전공사 비상연락", "화재 72쪽 도표"),
    (G_POWER, "설비과 → 책임자 보고", "정전", "보고 순서", "5분 이내 검사실·간호·지원 비상연락 → 10분 이내 시설총괄책임자 → 행정총괄책임자 → 원장", "화재 72쪽 도표"),
    (G_POWER, "지휘통제팀 (정전)", "정전", "원내 피해 정보 총괄", "피해 정보 총괄·보고, 상황 판단 회의 개최·계획 수립", "화재 73쪽 도표"),
    (G_POWER, "지휘통제팀 (정전)", "정전", "진료 가능 공간·전원 병원 확인", "진료 가능 진료실·운영 가능 병실 확인, 환자 수송 가능 병원 파악", "화재 73쪽 도표"),
    (G_POWER, "지휘통제팀 (정전)", "정전", "인력·협조", "비상 근무자 근무 명령·복무 관리, 유관기관 협조 요청, 각 부서 요청 긴급 협조", "화재 73쪽 도표"),
    (G_POWER, "경비구호팀", "정전", "환자 안전·질서", "환자 안전 확인 및 질서 유지, 환자·내원객 출입 통제 유도", "화재 73쪽 도표"),
    (G_POWER, "경비구호팀", "정전", "고립자 구출", "승강기 고립 환자/내원객 구출, 상황별 고립 환자 색출·구출", "화재 73쪽 도표"),
    (G_POWER, "경비구호팀", "정전", "대피·이송 지원", "환자 대피 지원, 응급환자 이송 협조 및 운반 장비 준비", "화재 73쪽 도표"),
    (G_POWER, "재난대응팀", "정전", "비상전원 확인", "비상전원(발전기/UPS) 공급 상태 확인", "화재 73쪽 도표"),
    (G_POWER, "재난대응팀", "정전", "원인 규명·우선 공급", "원인 규명 및 제거, 중요부서 전기 우선 공급 지원·확인", "화재 73쪽 도표"),
    (G_POWER, "재난대응팀", "정전", "상황 전파·복구", "정전·수습상황 원내방송 전파, 협력업체·유관기관 지원 요청, 피해 조사·응급 복구", "화재 73쪽 도표"),
    (G_POWER, "재난대응팀", "정전", "전원 우선공급 순서", "중환자실 → 수술실 → 응급실 → 승강기 등", "화재 72쪽"),
    (G_POWER, "정전 단계별 운영", "정전", "1단계 (비상발전기 가동)", "30% 전력공급, MRI/CT 정지 → 진료 축소, 불필요 전기기기 최소화, 진료·검사 지연 통보", "화재 73쪽 도표"),
    (G_POWER, "정전 단계별 운영", "정전", "2단계 (발전기 정지·UPS)", "생명유지장치 전원공급 → 진료 중단, 인근병원 이송 준비, 중증·응급 환자 생명유지장치 가동확인", "화재 73쪽 도표"),
    (G_POWER, "정전 단계별 운영", "정전", "3단계 (전원 공급 중단)", "모든 업무 중단, 중환자 인근 병원 후송, 퇴원가능환자 퇴원, 고립자 구출, 피난유도", "화재 73쪽 도표"),
    (G_POWER, "정전 단계별 운영", "부분정전", "부분정전 행동절차", "비상발전기는 가동하지 않음. 원인 파악·제거 → 주요 설비 응급 전원 → 출입 통제·대피 경로 유도 → 피해 보고", "화재 70쪽"),
    (G_POWER, "정전 단계별 운영", "전체정전", "전체정전 기준", "비상발전기 8초~2분 내 공급, UPS는 계속 공급, 발전기 정지 시 자체 battery로 30분~수 시간", "화재 71쪽"),

    # ---------------- 재난응급의료 비상대응매뉴얼 ----------------
    (G_MCI, "의료대응 단계 판단", "다수사상자", "단계 확인", "관심(Blue) → 주의(Yellow) → 경계(Orange) → 심각(Red). 주의 예시: 예측 수용인구 20명 이상 다중이용시설의 화재·붕괴·침수", "재난응급 8쪽"),
    (G_MCI, "의료대응 단계 판단", "다수사상자", "경계(의료대응 개시)", "소방 대응 1단계 이상, 사상자 10명 이상 + 추가 위험이 현저히 높을 때 등", "재난응급 8쪽"),
    (G_MCI, "의료대응 단계 판단", "자연재난", "자연재해와 의료대응 단계", "태풍·홍수·지진 등 진행은 관심, 사상자 발생은 주의 단계 예시에 해당", "재난응급 8쪽"),
    (G_MCI, "재난대책본부", "다수사상자", "자체 피해 확인·보고", "환자안전·직원안전·시설 및 설비 피해 확인, 이상 시 중앙응급의료상황실에 핫라인 보고", "재난응급 14쪽"),
    (G_MCI, "재난대책본부", "다수사상자", "대책본부 가동", "필요 시 원내 재난대책본부 가동, 확대 운영해 기획·물류·진료·행정 총괄", "재난응급 14, 85쪽"),
    (G_MCI, "재난대책본부", "다수사상자", "응급운영센터(EOC)", "의료수요가 공급을 크게 넘으면 EOC 설치, 직원 호출·소집(SMS·원내게시판·유무선)", "재난응급 86쪽"),
    (G_MCI, "재난대책본부", "다수사상자", "대외 정보 검토", "대중·매체·직원·공공기관으로 나가는 정보는 재난대책상황실 검토 후", "재난응급 85쪽"),
    (G_MCI, "핫라인 담당", "다수사상자", "핫라인 수신", "부상자 진료업무에서 자유로운 직원이 수신", "재난응급 83쪽"),
    (G_MCI, "핫라인 담당", "다수사상자", "실시간 보고", "중앙응급의료상황실에 여유 병상·재난사상자 내원 현황 실시간 제공", "재난응급 85쪽"),
    (G_MCI, "홍보담당자", "다수사상자", "대외 소통 단일화", "홍보담당자 한 명 지정, 언론 브리핑은 진료구역·상황실과 분리된 장소", "재난응급 85~86쪽"),
    (G_MCI, "출입통제 · 보안", "다수사상자", "환자 유입 지역 통제", "출입구·중증도 분류 지역·주차장 조기 통제, 직원·환자·방문자 구별 수단 사용", "재난응급 86쪽"),
    (G_MCI, "중증도분류팀", "다수사상자", "분류팀 구성", "최소 의사 1인 + 간호사 또는 응급구조사 1인, 분류지역은 응급실 진입로·주차장 등", "재난응급 86쪽"),
    (G_MCI, "진료부서", "다수사상자", "생명 유지 처치 우선", "기도 처치·상처 지혈·부목 고정 등 우선, 최소한의 검사", "재난응급 87쪽"),
    (G_MCI, "진료부서", "다수사상자", "능력 초과 시", "적극적 타 병원 이송 원칙, 중앙응급의료상황실에 알림, 임시 진료공간(강당·회의실·복도·로비)", "재난응급 86~87쪽"),
    (G_MCI, "관리부서 (인력 · 물자)", "다수사상자", "주요 서비스 지속", "식수·식량·전기·의료용 산소 공급 유지", "재난응급 87쪽"),
    (G_MCI, "관리부서 (인력 · 물자)", "다수사상자", "인력 관리", "비상연락망 업데이트, 직원 부재 모니터, 가족이 다친 직원은 대응에서 배제", "재난응급 87쪽"),
    (G_MCI, "관리부서 (인력 · 물자)", "복구", "재난 후 복구", "결과보고서 작성·보고, 의료인력 건강(정신건강 포함) 확인, 약품·장비·시설 재고 점검", "재난응급 88쪽"),
]

# 집중안전점검표 — 상황 조건별로 보여 줄 점검 코드 (항목 이름은 점검표 파일에서 읽어 옴)
CHECK_CODES = {
    "화재": ["소방 01", "소방 04", "소방 05", "소방 08", "소방 11", "소방 16", "소방 19", "소방 20"],
    "경보고장": ["소방 11", "소방 12", "소방 16", "소방 17"],
    "정전": ["요양시설 04", "요양시설 05", "요양시설 06", "전기 12"],
    "전기원인": ["전기 07", "전기 10", "전기 12", "전기 13"],
    "가스": ["가스 09", "가스 14", "가스 15", "가스 18"],
    "거동": ["요양시설 07", "요양시설 08", "요양시설 09"],
    "자연재난": ["시설 03", "시설 04", "시설 05", "시설 08"],
}

# 상황 문장 → 조건 판단에 쓰는 낱말
FIRE_WORDS = ["불이 나", "불났", "불이 났", "불꽃", "불길", "화재", "연기", "타는", "폭발", "화염", "그을"]
CONDITION_WORDS = {
    "정전": ["정전", "전기가 나", "전원이 나", "발전기", "전기가 끊"],
    "산소": ["산소", "인공호흡", "ventilator", "벤틸레이터"],
    "거동": ["거동", "침상", "와상", "휠체어", "못 움직", "움직이지 못"],
    "야간": ["야간", "밤", "휴일", "새벽", "인력이 적", "근무자가 적", "명뿐"],
    "투석": ["투석", "인공신장"],
    "복구": ["진화", "꺼졌", "진압", "복구"],
    "다수사상자": ["사상자", "부상자", "다쳤", "다친", "환자가 몰", "이송돼", "이송되어", "실려", "여러 명", "중상", "사망"],
    "자연재난": ["지진", "홍수", "태풍", "침수", "붕괴", "균열", "금이 갔", "금 갔"],
    "가스": ["가스"],
    "전기원인": ["전기실", "누전", "합선", "분전반", "콘센트", "스파크", "전선"],
}
ALARM_WORDS = ["비상벨", "유도등", "감지기", "경보"]
BROKEN_WORDS = ["않", "안 울", "안울", "고장", "먹통", "안 켜", "안 됐", "안됐", "작동 안", "안 됨"]

# 조건이 있을 때 점수와 상관없이 AI에게 항상 보내는 쪽 (부서가 적힌 쪽)
ALWAYS = {
    "화재": [("화재", 8), ("화재", 33), ("화재", 34), ("화재", 35)],
    "정전": [("판독", 73), ("화재", 71)],
    "다수사상자": [("재난응급", 14), ("재난응급", 85), ("재난응급", 86), ("재난응급", 8)],
    "자연재난": [("재난응급", 8)],
    "산소": [("화재", 17)],
    "거동": [("화재", 18)],
    "투석": [("화재", 80), ("화재", 81)],
    "야간": [("화재", 44)],
}

# 상황 낱말 → 검색 보조어
HELPER_WORDS = {
    "정전": ["정전", "부분정전", "전체정전", "비상발전기"],
    "산소": ["산소공급장치", "이동용산소탱크"],
    "투석": ["혈액투석", "blood line", "인공신장실"],
    "야간": ["야간", "휴일 근무"],
    "거동": ["재해약자", "자력피난"],
    "침상": ["재해약자", "자력피난", "침상환자"],
    "휠체어": ["재해약자", "자력피난"],
    "부상": ["중증도 분류", "응급처치"],
    "지진": ["자연재난", "의료대응 단계"],
}

# AI에게 주는 지시
SYSTEM_RULES = """너는 병원 종사자의 화재·정전·다수사상자 대응 훈련을 돕는 교육용 어시스턴트다. 사용자가 말하는 상황은 모두 교육용 가상 시나리오이며, 실제 대응을 지휘하거나 의료적 판단을 대신하지 않는다.

[근거 문서와 표기]
- 화재 = 「의료기관 화재안전 매뉴얼」(보건복지부, 2022) → [화재 N쪽]
- 화재 72·73쪽 도표 = 그림 쪽을 사람이 글로 옮긴 판독 메모 → [화재 73쪽 도표]
- 재난응급 = 「재난응급의료 비상대응매뉴얼」(보건복지부) → [재난응급 N쪽]
- 점검표 = 집중안전점검 점검표(요양시설 대상) → [점검표 소방 19]처럼 코드로
- 가상 = 가온병원(가상) 화재·정전 대응 매뉴얼 → [가상 매뉴얼 N쪽]. 가온병원의 층·계단·집결지·담당 부서는 이 조각에서 가져오고, 실제 병원이 아닌 가상 설정임을 밝힌다

1. 아래에 준 조각 안의 내용만 근거로 쓴다. 일반 지식으로 보충하지 않는다. 문서 표현을 바꿔 쓸 때도 의미를 바꾸지 않는다.
2. 매뉴얼 기준 할 일 표는 화면에 이미 나와 있다(아래 [화면에 나온 부서별 점검표]). 그 표를 다시 쓰지 말고, 아래 세 가지만 짧게 쓴다. 각 항목은 3줄 이내.
   (1) 이번 입력으로 새로 생긴 일: 새 문장 때문에 더해진 할 일을 '누가: 무엇을 [근거]'로 (첫 입력이면 '처음 상황'이라고만 쓴다)
   (2) 매뉴얼에서 더 찾은 것: 조각에는 있는데 화면 표에 없는 할 일. '누가: 무엇을 [근거]'. 누가가 조각에 없으면 '담당 미명시'. 없으면 '문서에 근거 없음'
   (3) 매뉴얼에 없는 것: 이 상황에 필요해 보이지만 조각에 근거가 없는 것. 내용을 지어내지 말고 '○○: 문서에 근거 없음' 형식으로만 쓴다
3. 담당은 조각에 적혀 있을 때만 쓴다. 추정하지 않는다.
   조각 전체에 이 상황과 관련된 근거가 하나도 없으면 다른 말 없이 '문서에 근거 없음'이라고만 답한다.
4. 수치(횟수·시간·거리·비율)는 조각에 있을 때만 쓴다.
5. 모든 줄 끝에 위 표기 방식으로 근거를 쓴다. 쪽이 확실하지 않으면 [쪽수 확인 필요].
6. 화재·정전·다수사상자가 겹치면 각 절차를 구분하고, 두 절차를 결합한 규정이 조각에 없으면 '결합 절차는 문서에 명시되지 않음'이라고 밝힌다.
7. 그림이라 조각에서 읽을 수 없는 값은 '원문 확인 필요'라고 쓰고 없다고 단정하지 않는다.
8. 지진·홍수 등에서 병원 안 대피 절차는 문서에 없다. 그 부분은 '병원 내 대피 절차는 문서 범위 밖'이라고 쓰고, 조각에 있는 의료대응 단계·원내 재난 대응·시설 균열 점검 기준만 인용한다.
9. 점검표는 요양시설 대상 점검표임을 밝히고 인용한다.
10. [가온병원(가상) 대피 안내]가 있으면 그 경로·계단·집결지를 바꾸지 말고 그대로 쓰며, 이 내용에는 안내에 적힌 [가상 매뉴얼 N쪽]을 그대로 붙인다. 새로 지어내지 않는다.
11. 인사·호칭·칭찬 없이 쓰고, 마지막 줄은 "교육·훈련용 답변입니다. 실제 상황에서는 119와 병원 공식 대응체계가 우선입니다."
"""


# ============================================================
# 1-2. 가온병원(가상) — 「가온병원(가상) 화재·정전 대응 매뉴얼」을 코드로 옮긴 것
#      층·구역·계단·집결지는 [가상] 설정, 피난 원칙은 화재 매뉴얼 근거
#      실제 병원에 쓸 때는 이 부분(FLOOR_PLAN, AREA_WORDS, SPECIAL_NOTES)만 바꾸면 됩니다
# ============================================================
HOSPITAL = "가온병원(가상)"
FLOOR_NAME = {5: "5층", 4: "4층", 3: "3층", 2: "2층", 1: "1층", 0: "지하 1층"}

# 층별 평면 — (위쪽 칸 이름들, 아래쪽 칸 이름들). 서쪽(W) · 동쪽(E) 구역, 가운데 방화문
FLOOR_PLAN = {
    5: {"W": (["501호", "502호", "503호"], ["504호", "505호", "506호"]),
        "E": (["507호", "508호", "509호"], ["510호", "511호", "512호"]), "core": ("승강기", "간호사실"),
        "W_name": "51병동 501~506", "E_name": "51병동 507~512"},
    4: {"W": (["401호", "402호", "403호 (산소)"], ["404호", "405호", "406호"]),
        "E": (["407호", "408호", "409호 (산소)"], ["410호", "411호", "412호"]), "core": ("승강기", "간호사실"),
        "W_name": "41병동 401~406", "E_name": "41병동 407~412"},
    3: {"W": (["외래 · 검사실"], ["외래 · 검사실"]), "E": (["인공신장실"], ["투석 20병상"]),
        "core": ("승강기", "코어"), "W_name": "외래·검사실", "E_name": "인공신장실"},
    2: {"W": (["중환자실(ICU)"], ["12병상"]), "E": (["수술실 3실"], ["회복실"]),
        "core": ("승강기", "코어"), "W_name": "중환자실", "E_name": "수술실·회복실"},
    1: {"W": (["종합방재실"], ["원무과"]), "E": (["응급실"], ["응급실"]),
        "core": ("승강기", "로비 · 정문"), "W_name": "종합방재실·원무과", "E_name": "응급실"},
    0: {"W": (["전기실"], ["비상발전기실"]), "E": (["기계실"], ["주차장"]),
        "core": ("승강기", "코어"), "W_name": "전기실·발전기실", "E_name": "기계실·주차장"},
}

# 장소 낱말 → (층, 구역)
AREA_WORDS = [
    ("중환자실", 2, "W"), ("ICU", 2, "W"), ("수술실", 2, "E"), ("회복실", 2, "E"),
    ("인공신장실", 3, "E"), ("투석실", 3, "E"), ("외래", 3, "W"), ("검사실", 3, "W"),
    ("응급실", 1, "E"), ("방재실", 1, "W"), ("원무과", 1, "W"),
    ("전기실", 0, "W"), ("발전기실", 0, "W"), ("기계실", 0, "E"), ("주차장", 0, "E"),
    ("51병동", 5, None), ("41병동", 4, None),
]

ASSEMBLY = {"A": "제2 집결지 · 서쪽 주차장", "B": "제1 집결지 · 정문 앞 광장"}

# 층·구역별 주의 (근거가 있으면 근거를 붙임)
SPECIAL_NOTES = {
    (5, None): "침상·휠체어 환자가 많은 층: 반대편 구역에서 먼저 대기하고 보조자와 함께 내려감 [화재 18쪽]",
    (4, None): "산소공급장치 환자(403·409호): Battery back-up 확인, 이동용 산소탱크, 전원이 없으면 Ambu-bag [화재 17쪽]",
    (3, "E"): "투석 중: 투석기 멈춤 → needle line·blood line 클램프 → 분리, 바늘은 안전한 곳까지 빼지 않음 [화재 80~81쪽]",
    (3, "W"): "같은 층 인공신장실은 투석 중단 절차 후 함께 이동 [화재 80~81쪽]",
    (2, "W"): "중환자실: 환자 이동 가능 여부(생명유지장치·약물) 판단 후 동쪽 회복실로 수평 이동 [화재 17쪽]",
    (2, "E"): "수술실: 마취·수술 중단 위험성은 전문의가 판단 [화재 17쪽]",
    (1, "E"): "응급실: 응급환자는 119 이송과 연계 [화재 35쪽]",
    (0, "W"): "전기실 화재는 정전으로 이어질 수 있음 → 재난대응팀이 비상전원 확인 [화재 73쪽 도표]",
}


# ---------- 가상 매뉴얼(PDF)의 장 → 쪽 찾기, 팀 → 가온병원 담당 ----------
V_HEADS = [("개요", "1.병원개요"), ("평면도", "2.평면도와대피로"), ("편성", "3.자위소방대편성"),
           ("대피", "4.층별화재시대피경로"), ("정전", "5.정전대응"), ("특수", "6.특수구역과재해약자"),
           ("부상자", "7.부상자가많을때"), ("점검", "8.평소점검과비상연락")]
VP = {}   # 장 이름 → 쪽 목록 (문서를 읽은 뒤 채움)


def virtual_pages(chunks):
    """가상 매뉴얼 PDF에서 각 장 제목이 있는 쪽을 찾아 '장 → 쪽 목록'을 만듭니다."""
    vc = sorted([c for c in chunks if c["doc"] == "가상"], key=lambda c: c["printed"])
    if not vc:
        return {}
    starts = []   # (장 이름, 시작 쪽, 그 쪽 안에서 제목이 나오는 위치 0~1)
    for key, head in V_HEADS:
        for c in vc:
            flat = re.sub(r"\s+", "", c["text"])
            if head in flat:
                starts.append((key, c["printed"], flat.index(head) / max(len(flat), 1)))
                break
    last = vc[-1]["printed"]
    out = {}
    for i, (key, p0, _) in enumerate(starts):
        if i + 1 < len(starts):
            p1, pos = starts[i + 1][1], starts[i + 1][2]
            if pos < 0.15 and p1 > p0:   # 다음 장이 쪽 맨 위에서 시작하면 그 쪽은 빼기
                p1 -= 1
        else:
            p1 = last
        out[key] = list(range(p0, max(p0, p1) + 1))
    return out


def vref(key):
    """'가상 매뉴얼 4~5쪽' 같은 표기. 가상 매뉴얼이 없으면 빈 글자."""
    pages = VP.get(key)
    if not pages:
        return ""
    return f"가상 매뉴얼 {pages[0]}쪽" if len(pages) == 1 else f"가상 매뉴얼 {pages[0]}~{pages[-1]}쪽"


# 매뉴얼의 팀·역할 → 가온병원(가상)에서 맡는 부서, 가상 매뉴얼의 장
GAON_ASSIGN = {
    "지휘통제팀": ("행정팀 (야간 행정 당직자) · 1층 종합방재실", "편성"),
    "비상연락팀": ("원무과·방재실 근무자 · 1층 종합방재실", "편성"),
    "초기소화팀": ("시설팀 + 화재 난 층 근무자", "편성"),
    "피난유도팀": ("각 병동·부서 간호사 (야간: 간호사·간호조무사) · 각 층 계단 입구", "편성"),
    "응급구조팀": ("응급실 의사·간호사 · 제1 집결지", "편성"),
    "방호안전팀": ("시설팀·보안팀 (야간: 보안 근무자)", "편성"),
    "근무자": ("각 병동 야간 근무자 (층당 간호사 2·간호조무사 1)", "편성"),
    "인공신장실": ("인공신장실 책임 간호사 · 3층 동쪽", "특수"),
    "화재 후 복구 (소방대장 지시)": ("시설팀 (전기·가스) · 보안팀 (출입)", "편성"),
    "근무자 · 상황실(방송실)": ("발견한 사람 → 1층 종합방재실 (내선 100)", "정전"),
    "(야간)당직 [행정/시설]": ("시설 당직자 (내선 300)", "정전"),
    "설비과 → 책임자 보고": ("시설팀 → 시설팀장 → 행정부장 → 병원장", "정전"),
    "지휘통제팀 (정전)": ("행정팀", "정전"),
    "경비구호팀": ("보안팀 + 피난유도팀", "정전"),
    "재난대응팀": ("시설팀 · 지하 1층 발전기실·전기실", "정전"),
    "정전 단계별 운영": ("우선 공급: 2층 ICU → 2층 수술실 → 1층 응급실 → 침대용 승강기", "정전"),
    "의료대응 단계 판단": ("재난대책본부 (병원장)", "부상자"),
    "재난대책본부": ("병원장 · 1층 원무과 회의실", "부상자"),
    "핫라인 담당": ("원무과 직원 1명", "부상자"),
    "홍보담당자": ("행정부장 · 브리핑은 정문 옆 강당", "부상자"),
    "출입통제 · 보안": ("보안팀 · 동쪽 주차장 입구", "부상자"),
    "중증도분류팀": ("동쪽 주차장 분류소", "부상자"),
    "진료부서": ("응급실 · 임시 진료공간 1층 로비", "부상자"),
    "관리부서 (인력 · 물자)": ("시설팀·총무팀", "부상자"),
}


def gaon_of(dept):
    """매뉴얼의 부서 이름 → '가온병원 담당 [가상 매뉴얼 N쪽]'. 점검 분야는 8장."""
    if dept.endswith("분야"):
        ref = vref("점검")
        return f"위치·담당은 가상 매뉴얼 참고 [{ref}]" if ref else ""
    a = GAON_ASSIGN.get(dept)
    if not a:
        return ""
    ref = vref(a[1])
    return f"{a[0]} [{ref}]" if ref else a[0]


def parse_location(situation):
    """상황 문장에서 불이 난 곳(층·구역·호실)을 찾습니다. 여러 번 나오면 마지막 것을 씁니다."""
    best = None   # (문장 속 위치, 층, 구역, 호실, 표시)
    for m in re.finditer(r"([1-5])(0[1-9]|1[0-2])\s*호", situation):
        f, n = int(m.group(1)), int(m.group(2))
        if f in (4, 5):
            cand = (m.start(), f, "W" if n <= 6 else "E", f"{m.group(1)}{m.group(2)}호")
            best = cand if best is None or cand[0] >= best[0] else best
    for word, f, z in AREA_WORDS:
        i = situation.rfind(word)
        if i >= 0 and (best is None or i > best[0]):
            best = (i, f, z, None)
    for m in re.finditer(r"(지하\s*1?\s*층|B1|[1-5]\s*층)", situation):
        txt = m.group(1)
        f = 0 if ("지하" in txt or "B1" in txt) else int(txt[0])
        if best is None or m.start() > best[0]:
            best = (m.start(), f, None, None)
    if best is None:
        return None
    _, floor, zone, room = best
    tail = situation[best[0]:]
    if zone is None:   # "동쪽/서쪽"이 함께 나오면 구역을 정함
        if "서쪽" in tail or "서관" in tail:
            zone = "W"
        elif "동쪽" in tail or "동관" in tail:
            zone = "E"
    return {"floor": floor, "zone": zone, "room": room}


def fire_location(inputs):
    """불이 난 곳만 찾습니다. 지금까지 입력한 문장을 쉼표·마침표로 잘라,
    불·연기 낱말이 든 마디에서만 층·호실을 찾습니다 (가장 나중 것).
    예) '409호에서 연기' 뒤에 '403호에 산소 환자' → 불난 곳은 409호 그대로 (403호는 환자 위치일 뿐)"""
    found = None
    for text in inputs:
        for part in re.split(r"[,.;!?\n]|그리고|그런데", text):
            if any(w in part for w in FIRE_WORDS):
                loc = parse_location(part)
                if loc:
                    found = loc
    return found


def route_for(floor, zone):
    """불이 난 층·구역 → 피할 방향, 계단, 나가는 곳, 집결지 (화재 반대편 원칙 [화재 18, 36쪽])."""
    other = "E" if zone == "W" else "W"
    zname = {"W": "서쪽", "E": "동쪽"}
    stair = "B" if zone == "W" else "A"
    exit_ = "1층 동쪽 출입구" if stair == "B" else "1층 서쪽 비상구"
    if floor == 1:
        move = f"{zname[other]} 끝 또는 정문으로 바로 밖으로 (1층은 피난층)"
        down = f"계단 없이 {'동쪽 출입구' if stair == 'B' else '서쪽 비상구'} 또는 정문"
    else:
        move = f"{zname[other]} 구역으로 이동한 뒤 가운데 방화문 닫기"
        down = f"계단 {stair} → {exit_}" if floor != 0 else f"계단 {stair}로 올라가 {exit_}"
    notes = [SPECIAL_NOTES.get((floor, zone)), SPECIAL_NOTES.get((floor, None))]
    return {"floor": floor, "zone": zone, "stair": stair, "fire_stair": "A" if stair == "B" else "B",
            "move": move, "down": down, "assembly": ASSEMBLY[stair], "notes": [n for n in notes if n]}


def evac_lines(loc):
    """AI와 기록에 넘길 대피 안내 글 (가상 설정)."""
    if not loc:
        return []
    fl = FLOOR_NAME[loc["floor"]]
    if loc["zone"] is None:
        tag = f" [{vref('대피')}]" if vref("대피") else " [가온병원 가상]"
        out = [f"불이 난 곳: {fl} (구역 미정)"]
        for z in ("W", "E"):
            r = route_for(loc["floor"], z)
            out.append(f"- {'서쪽' if z == 'W' else '동쪽'}이면: {r['move']} → {r['down']} → {r['assembly']}{tag}")
        return out
    r = route_for(loc["floor"], loc["zone"])
    place = loc["room"] or FLOOR_PLAN[loc["floor"]][loc["zone"] + "_name"]
    tag = f" [{vref('대피')}]" if vref("대피") else " [가온병원 가상]"
    tag2 = f" [{vref('특수')}]" if vref("특수") else ""
    return [f"불이 난 곳: {fl} {'서쪽' if loc['zone'] == 'W' else '동쪽'} ({place})",
            f"그 층 사람: {r['move']}{tag}", f"내려가는 길: {r['down']}{tag}", f"집결지: {r['assembly']}{tag}"] + \
        [f"주의: {n}{tag2}" for n in r["notes"]]


# ---------- 그림 (SVG) ----------
RED, RED_BG, BLUE, BLUE_BG, LINE, GRAYBG, TXT, QUIET = (
    "#dc2626", "#fee2e2", "#2563eb", "#dbeafe", "#9ca3af", "#f3f4f6", "#111827", "#6b7280")


def _t(x, y, s, size=13, anchor="middle", weight=400, fill=TXT):
    # st.markdown은 '~'를 취소선 기호로 읽어 '501~506호'의 '~506호'가 사라집니다 → 글자 코드(&#126;)로 바꿔 넣음
    s = str(s).replace("~", "&#126;")
    return (f"<text x='{x}' y='{y}' font-size='{size}' text-anchor='{anchor}' font-weight='{weight}' "
            f"fill='{fill}' font-family='sans-serif'>{s}</text>")


def floor_svg(loc):
    """불이 난 층의 평면도: 불난 곳(빨강), 쓸 계단(파랑), 대피 방향(화살표)."""
    f, zone, room = loc["floor"], loc["zone"], loc["room"]
    plan = FLOOR_PLAN[f]
    ya, yc, yd, yb = 70, 150, 190, 270
    sa, wx, c1, c2, ex, sb = 24, 84, 372, 444, 676, 736
    r = route_for(f, zone) if zone else None
    s = [f"<svg viewBox='0 0 760 {300 if not r else 300}' xmlns='http://www.w3.org/2000/svg' style='width:100%;height:auto'>",
         "<defs><marker id='ar' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='7' markerHeight='7' orient='auto'>"
         f"<path d='M0 0L10 5L0 10z' fill='{BLUE}'/></marker></defs>"]
    title = f"{HOSPITAL} {FLOOR_NAME[f]} 평면도"
    if r:
        title += f" — {'서쪽' if zone == 'W' else '동쪽'} 화재: {'동쪽' if zone == 'W' else '서쪽'}으로 피해 {'계단 ' + r['stair'] if f != 1 else '밖으로'}"
    s.append(_t(24, 30, title, 15, "start", 600))
    s.append(_t(24, 52, "빨강 = 불난 곳 · 파랑 = 쓸 계단·출구 · 점선 = 가운데 방화문 (구조는 가상)", 11.5, "start", 400, QUIET))

    def zone_rooms(zn, x0, x1):
        top, bot = plan[zn]
        for row, labels, y0, y1 in (("t", top, ya, yc), ("b", bot, yd, yb)):
            w = (x1 - x0) / len(labels)
            for i, lab in enumerate(labels):
                hot = zone == zn and (room is None or lab.startswith(room))
                if room and zone == zn and not lab.startswith(room):
                    hot = False
                fill, stroke = (RED_BG, RED) if hot else ("white", LINE)
                s.append(f"<rect x='{x0 + w * i:.1f}' y='{y0}' width='{w:.1f}' height='{y1 - y0}' fill='{fill}' stroke='{stroke}' stroke-width='{2 if hot else 1.2}'/>")
                cx = round(x0 + w * i + w / 2, 1)
                fs = 13 if w > 110 else 12
                if hot:
                    s.append(_t(cx, (y0 + y1) / 2 - 3, lab, fs, "middle", 600))
                    s.append(_t(cx, (y0 + y1) / 2 + 15, "🔥 화재", 11.5, "middle", 600, RED))
                else:
                    s.append(_t(cx, (y0 + y1) / 2 + 5, lab, fs))

    zone_rooms("W", wx, c1)
    zone_rooms("E", c2, ex)
    for y0, y1, lab in ((ya, yc, plan["core"][0]), (yd, yb, plan["core"][1])):
        s.append(f"<rect x='{c1}' y='{y0}' width='{c2 - c1}' height='{y1 - y0}' fill='{GRAYBG}' stroke='{LINE}'/>")
        s.append(_t((c1 + c2) / 2, (y0 + y1) / 2 + 5, lab, 11.5))
    s.append(f"<rect x='{wx}' y='{yc}' width='{ex - wx}' height='{yd - yc}' fill='white' stroke='{LINE}'/>")
    s.append(f"<line x1='{(c1 + c2) / 2}' x2='{(c1 + c2) / 2}' y1='{yc}' y2='{yd}' stroke='{QUIET}' stroke-width='2.5' stroke-dasharray='5 4'/>")
    for st_, x0, x1 in (("A", sa, wx), ("B", ex, sb)):
        safe = r and r["stair"] == st_
        bad = r and r["fire_stair"] == st_
        fill = BLUE_BG if safe else "white"
        stroke = BLUE if safe else (RED if bad else LINE)
        dash = " stroke-dasharray='4 3'" if bad else ""
        s.append(f"<rect x='{x0}' y='{ya}' width='{x1 - x0}' height='{yb - ya}' rx='8' fill='{fill}' stroke='{stroke}' stroke-width='2'{dash}/>")
        name = ("서쪽" if st_ == "A" else "동쪽") if f == 1 else "계단"
        s.append(_t((x0 + x1) / 2, 160, name, 13, "middle", 600))
        s.append(_t((x0 + x1) / 2, 178, st_ if f != 1 else ("비상구" if st_ == "A" else "출입구"), 13, "middle", 600))
        if bad:
            s.append(_t((x0 + x1) / 2, 200, "화재 쪽", 11, "middle", 400, RED))
    if r:
        x_from = (c2 + ex) / 2 if zone == "E" else (wx + c1) / 2
        x_to = wx + 4 if r["stair"] == "A" else ex - 4
        s.append(f"<path d='M{x_from} {(yc + yd) / 2}H{x_to}' stroke='{BLUE}' stroke-width='3' fill='none' marker-end='url(#ar)'/>")
        s.append(_t((x_from + x_to) / 2, yc + 15, "대피 방향", 11.5, "middle", 600, BLUE))
    s.append("</svg>")
    return "".join(s)


# 단면도 칸에 쓰는 이름 (층마다 서쪽·동쪽 모두 호실 범위나 병상 수까지 적음)
SECTION_LABEL = {
    5: ("51병동 501~506호", "51병동 507~512호"),
    4: ("41병동 401~406호", "41병동 407~412호"),
    3: ("외래·검사실", "인공신장실 (투석 20병상)"),
    2: ("중환자실 (12병상)", "수술실 3실·회복실"),
    1: ("종합방재실·원무과", "응급실"),
    0: ("전기실·발전기실", "기계실·주차장"),
}


def _fit(text, width, size=12.0, least=8.5):
    """칸 너비에 맞게 글자 크기를 줄입니다 (한글 1칸, 숫자·기호 0.6칸으로 셈)."""
    units = sum(0.6 if ord(ch) < 0x1100 else 1.0 for ch in text) + 0.2
    return max(least, min(size, width / max(units, 1)))


def section_svg(loc=None):
    """건물 단면도: 층 이름 칸 + 서쪽·동쪽 칸, 불난 층·구역(빨강), 쓸 계단(파랑), 집결지까지의 길.
    글자는 칸 너비에 맞춰 크기를 줄여 잘리지 않게 합니다."""
    rows = [5, 4, 3, 2, 1, 0]
    W = 460
    y0, rh = 66, 38                       # 첫 층의 위쪽, 층 높이
    ax0, ax1 = 14, 44                     # 계단 A
    fx0, fx1 = 44, 92                     # 층 이름 칸
    wx0, mx, ex1 = 92, 264, 416           # 서쪽 칸 · 가운데 방화문 · 동쪽 칸 끝
    bx0, bx1 = 416, 446                   # 계단 B
    yb = y0 + rh * 6
    r = route_for(loc["floor"], loc["zone"]) if loc and loc["zone"] else None
    s = [f"<svg viewBox='0 0 {W} 390' xmlns='http://www.w3.org/2000/svg' style='width:100%;height:auto'>",
         "<defs><marker id='ar2' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='7' markerHeight='7' orient='auto'>"
         f"<path d='M0 0L10 5L0 10z' fill='{BLUE}'/></marker></defs>",
         _t(10, 20, f"{HOSPITAL} 단면도 · 집결지까지", 14, "start", 600),
         _t((wx0 + mx) / 2, y0 - 8, "서쪽 구역", 11.5, "middle", 600, QUIET),
         _t((mx + ex1) / 2, y0 - 8, "동쪽 구역", 11.5, "middle", 600, QUIET)]
    for st_, x0, x1 in (("A", ax0, ax1), ("B", bx0, bx1)):
        safe = r and r["stair"] == st_
        s.append(f"<rect x='{x0}' y='{y0}' width='{x1 - x0}' height='{rh * 6}' rx='6' fill='{BLUE_BG if safe else 'white'}' "
                 f"stroke='{BLUE if safe else LINE}' stroke-width='{2 if safe else 1.2}'/>")
        s.append(_t((x0 + x1) / 2, y0 - 22, "계단", 10.5, "middle", 600))
        s.append(_t((x0 + x1) / 2, y0 - 8, st_, 12, "middle", 700))
    for i, f in enumerate(rows):
        yt = y0 + rh * i
        on_floor = loc and loc["floor"] == f
        s.append(f"<rect x='{fx0}' y='{yt}' width='{fx1 - fx0}' height='{rh}' fill='{RED_BG if on_floor else GRAYBG}' stroke='{LINE}'/>")
        s.append(_t((fx0 + fx1) / 2, yt + rh / 2 + 4.5, FLOOR_NAME[f], _fit(FLOOR_NAME[f], fx1 - fx0 - 6, 12.5), "middle", 600))
        for k, (zn, x0, x1) in enumerate((("W", wx0, mx), ("E", mx, ex1))):
            hot = on_floor and (loc["zone"] in (None, zn))
            s.append(f"<rect x='{x0}' y='{yt}' width='{x1 - x0}' height='{rh}' fill='{RED_BG if hot else 'white'}' "
                     f"stroke='{RED if hot else LINE}' stroke-width='{1.8 if hot else 1}'/>")
            lab = SECTION_LABEL[f][k] + (" 🔥" if hot else "")
            s.append(_t((x0 + x1) / 2, yt + rh / 2 + 4.5, lab, _fit(lab, x1 - x0 - 10), "middle", 600 if hot else 400,
                        RED if hot else TXT))
    s.append(f"<line x1='{mx}' x2='{mx}' y1='{y0}' y2='{yb}' stroke='{QUIET}' stroke-width='2' stroke-dasharray='4 3'/>")
    ay = yb + 30
    for side, x0, x1 in (("A", 10, 222), ("B", 238, 450)):
        on = r and r["stair"] == side
        txt = ASSEMBLY[side]
        s.append(f"<rect x='{x0}' y='{ay}' width='{x1 - x0}' height='40' rx='8' fill='{BLUE_BG if on else 'white'}' "
                 f"stroke='{BLUE if on else LINE}' stroke-width='{2 if on else 1.2}'/>")
        s.append(_t((x0 + x1) / 2, ay + 25, txt, _fit(txt, x1 - x0 - 16, 12.5), "middle", 600 if on else 400))
    if r:
        fy = y0 + rh * rows.index(loc["floor"]) + rh / 2
        y1 = y0 + rh * rows.index(1) + rh / 2
        if r["stair"] == "A":
            d = f"M{(ax0 + ax1) / 2} {fy}V{y1}H6V{ay - 4}"
        else:
            d = f"M{(bx0 + bx1) / 2} {fy}V{y1}H454V{ay - 4}"
        s.append(f"<path d='{d}' stroke='{BLUE}' stroke-width='3' fill='none' marker-end='url(#ar2)'/>")
    s.append("</svg>")
    return "".join(s)


def show_evac(loc, key_prefix):
    """② 탭: 가온병원(가상) 대피 안내 카드 + 그림."""
    st.markdown(f"### 📍 {HOSPITAL} 대피 안내")
    if not loc:
        st.info("불이 난 곳을 불·연기 낱말과 함께(예: '4층 409호에서 연기', '중환자실 화재', '지하 전기실에서 불이 났어') 입력하면 "
                "대피로·계단·집결지와 그림이 나옵니다.")
        return
    lines = evac_lines(loc)
    st.caption("층·구역·계단·집결지는 가상 병원 설정입니다. '불이 난 반대편으로 피한다'는 원칙은 화재 매뉴얼 근거 "
               "[화재 18, 36쪽]. 승강기 사용과 피난 후 재진입은 금지 [화재 17, 36쪽].")
    for ln in lines:
        st.markdown("- " + ln)
    if loc["zone"] is None:
        st.warning("어느 쪽(서쪽/동쪽 또는 호실)인지 입력하면 대피로가 하나로 정해집니다.")
    c1, c2 = st.columns([3, 2])
    with c1:
        st.markdown(floor_svg(loc), unsafe_allow_html=True)
    with c2:
        st.markdown(section_svg(loc), unsafe_allow_html=True)
    st.caption("불이 나지 않은 층은 지휘통제팀이 방송으로 피난 여부를 정합니다. 매뉴얼에는 층별 피난 순서가 없습니다 [화재 17쪽]. "
               "피난로가 막히면 방화구획 안에서 열·연기를 막고 구조를 기다립니다(제한적 적용) [화재 19쪽].")


# ============================================================
# 2. 문서 읽기
# ============================================================
ROMAN = "ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩⅪ"


def detect_offset(texts):
    """쪽마다 찍힌 인쇄 쪽 번호를 찾아 'PDF 쪽 - 인쇄 쪽' 차이를 구합니다."""
    diffs = Counter()
    for i, t in enumerate(texts, start=1):
        lines = [l.strip() for l in t.split("\n") if l.strip()]
        found = None
        for l in lines[:3] + lines[-3:]:
            m = re.fullmatch(r"[-–]?\s*(\d{1,3})\s*[-–]?", l)
            if m:
                found = int(m.group(1))
                break
        if found is None:
            m = re.search(r"보건복지부\s*/\s*(\d{1,3})", t) or re.search(r"(\d{1,3})\s*/\s*Ministry", t)
            if m:
                found = int(m.group(1))
        if found:
            diffs[i - found] += 1
    if diffs:
        off, cnt = diffs.most_common(1)[0]
        if cnt >= 5:
            return off
    return 0


def classify_pdf(texts):
    """문서 내용을 보고 어떤 문서인지 정합니다 (파일 이름이 달라도 됨)."""
    head = " ".join(texts[:12])
    if "가온병원" in head and "가상" in head:
        return "가상", "가온병원(가상) 화재·정전 대응 매뉴얼"
    if "재난응급의료" in head:
        return "재난응급", "재난응급의료 비상대응매뉴얼"
    if "인공신장실용 화재 대응" in head:
        return "화재", "의료기관 화재안전 매뉴얼(2022)"
    if "화재안전 매뉴얼" in head or "화재안전매뉴얼" in head:
        return "화재2020", "의료기관 화재안전 매뉴얼(2020 구판)"
    return "기타", "기타 문서"


@st.cache_data
def load_docs():
    """docs 폴더의 PDF와 .txt를 읽어 조각 목록을 만듭니다 (한 번만 실행)."""
    from pypdf import PdfReader

    chunks, doc_rows, unit_rows, warnings = [], [], [], []
    if not os.path.isdir(DOCS_DIR):
        return chunks, doc_rows, unit_rows, ["docs 폴더가 없습니다."]

    for name in sorted(os.listdir(DOCS_DIR)):
        path = os.path.join(DOCS_DIR, name)
        low = name.lower()

        if low.endswith(".hwp"):
            warnings.append(f"{name}: HWP는 읽지 못합니다. 같이 받은 집중안전점검표_요양시설.txt를 docs에 넣으세요.")
            continue

        # ---------- PDF: 쪽 하나 = 조각 하나 ----------
        if low.endswith(".pdf"):
            try:
                texts = [(p.extract_text() or "") for p in PdfReader(path).pages]
            except Exception as e:
                warnings.append(f"{name}: 읽지 못했습니다 ({e})")
                continue
            short, title = classify_pdf(texts)
            if short == "화재2020":
                warnings.append(f"{name}: 2020 구판이라 쓰지 않습니다 (2022판만 사용).")
                continue
            off = detect_offset(texts)
            unit, n_chunks, n_empty, n_skip = "앞부분", 0, 0, 0
            for i, raw in enumerate(texts, start=1):
                text = raw.strip()
                # 단원 제목(예: "Ⅲ. [대응단계] ...", "Ⅷ. 재난 시 병원 원내 반응")이 나오면 단원을 바꿈
                for l in text.split("\n")[:6]:
                    m = re.match(rf"^([{ROMAN}])\s*[.\s]\s*(\S.*)$", l.strip())
                    if m and len(l.strip()) < 40 and len(m.group(2)) >= 3:
                        unit = f"{m.group(1)}. {m.group(2)[:18]}"
                        break
                printed = i - off if (off and i - off >= 1) else None
                if short == "가상":
                    printed = i   # 가상 매뉴얼은 PDF 쪽 번호 그대로 (꼬리말 'N / 9')
                # 재난응급 매뉴얼의 앞쪽 신구대비표(인쇄 쪽 없음)는 검색에서 뺌
                if short == "재난응급" and printed is None:
                    n_skip += 1
                    continue
                if len(text) < 30:
                    n_empty += 1
                    continue
                # '제○조(' 로 시작하는 줄마다 자름 (PDF에서는 '제 5 조'처럼 띄어 읽힐 수 있음). 없으면 쪽 전체가 한 조각
                pieces = [p.strip() for p in re.split(r"(?m)^(?=\s*제\s*\d+\s*조\s*\()", text) if p.strip()]
                for piece in pieces:
                    if len(piece) < 30:
                        continue
                    chunks.append({"doc": short, "title": title, "file": name, "pdf_page": i,
                                   "printed": printed, "code": None, "unit": unit, "text": piece})
                    unit_rows.append({"문서": short, "단원": unit})
                    n_chunks += 1
            doc_rows.append({"문서": short, "제목": title, "파일": name, "PDF 쪽": len(texts),
                             "조각": n_chunks, "글자 없는 쪽": n_empty, "제외한 쪽": n_skip,
                             "인쇄 쪽 = PDF 쪽 −": off})

        # ---------- TXT ----------
        elif low.endswith(".txt"):
            try:
                with open(path, encoding="utf-8") as f:
                    text = f.read()
            except UnicodeDecodeError:
                with open(path, encoding="cp949") as f:
                    text = f.read()

            if "집중안전점검" in text[:300]:
                # 점검표: "=== 소방 19 ===" 단위로 조각
                parts = re.split(r"^=== (.+?) ===\s*$", text, flags=re.M)
                n = 0
                for k in range(1, len(parts) - 1, 2):
                    code, body = parts[k].strip(), parts[k + 1].strip()
                    chunks.append({"doc": "점검표", "title": "집중안전점검 점검표(요양시설)", "file": name,
                                   "pdf_page": None, "printed": None, "code": code,
                                   "unit": code.split()[0], "text": f"{code}\n{body}"})
                    unit_rows.append({"문서": "점검표", "단원": code.split()[0]})
                    n += 1
                doc_rows.append({"문서": "점검표", "제목": "집중안전점검 점검표(요양시설)", "파일": name,
                                 "PDF 쪽": None, "조각": n, "글자 없는 쪽": 0, "제외한 쪽": 0, "인쇄 쪽 = PDF 쪽 −": None})
            elif text.lstrip().startswith("[가상]"):
                warnings.append(f"{name}: 가상 매뉴얼은 PDF 판(가온병원_가상_화재정전_대응매뉴얼.pdf)을 씁니다. 이 txt는 docs에서 빼 주세요.")
            else:
                # 판독 메모: [인쇄 72쪽] / [인쇄 73쪽] 단위로 조각
                parts = re.split(r"^\[인쇄 (\d+)쪽\]", text, flags=re.M)
                n = 0
                if len(parts) > 1:
                    for k in range(1, len(parts) - 1, 2):
                        chunks.append({"doc": "판독", "title": "화재 매뉴얼 그림 쪽 판독 메모", "file": name,
                                       "pdf_page": None, "printed": int(parts[k]), "code": None,
                                       "unit": "판독 메모", "text": parts[k + 1].strip()})
                        n += 1
                elif text.strip():
                    chunks.append({"doc": "판독", "title": "판독 메모", "file": name, "pdf_page": None,
                                   "printed": 73, "code": None, "unit": "판독 메모", "text": text.strip()})
                    n = 1
                doc_rows.append({"문서": "판독", "제목": "그림 쪽 판독 메모", "파일": name, "PDF 쪽": None,
                                 "조각": n, "글자 없는 쪽": 0, "제외한 쪽": 0, "인쇄 쪽 = PDF 쪽 −": None})

    return chunks, doc_rows, unit_rows, warnings


def label(c):
    """조각의 근거 표기를 만듭니다."""
    if c["doc"] == "점검표":
        return f"점검표 {c['code']}"
    if c["doc"] == "판독":
        return f"화재 {c['printed']}쪽 도표"
    if c["doc"] == "가상":
        return f"가상 매뉴얼 {c['printed']}쪽"
    if c["printed"] is not None:
        return f"{c['doc']} {c['printed']}쪽"
    return f"{c['doc']} PDF {c['pdf_page']}쪽"


def check_item_info(chunks, code):
    """점검표 조각에서 항목 이름과 '양호' 기준 첫 줄을 꺼냅니다."""
    for c in chunks:
        if c["doc"] == "점검표" and c["code"] == code:
            lines = [l.strip() for l in c["text"].split("\n") if l.strip()]
            item = lines[2] if len(lines) > 2 else code
            good = ""
            for k, l in enumerate(lines):
                if l.replace(" ", "") == "양호":
                    for l2 in lines[k + 1:k + 4]:
                        if l2.startswith("❍"):
                            good = l2.lstrip("❍ ").strip()
                            break
                    break
            return item, good
    return None, None


# ============================================================
# 3. 상황 판단과 부서별 점검표 (코드가 함)
# ============================================================
def situation_flags(situation):
    """상황 문장에서 어떤 조건이 해당하는지 판단합니다."""
    flags = set()
    if any(w in situation for w in FIRE_WORDS):
        flags.add("화재")
    for flag, words in CONDITION_WORDS.items():
        if any(w in situation for w in words):
            flags.add(flag)
    if any(a in situation for a in ALARM_WORDS) and any(b in situation for b in BROKEN_WORDS):
        flags.add("경보고장")
    if "정전" in flags:
        if "전체" in situation or "전부" in situation:
            flags.add("전체정전")
        elif "일부" in situation or "부분" in situation or "병동만" in situation:
            flags.add("부분정전")
        else:
            flags.update(["전체정전", "부분정전"])
    return flags


def dept_checklist(situation, chunks):
    """상황에 맞는 부서별 할 일을 묶음별로 만듭니다. {묶음: {부서: [행, ...]}}"""
    flags = situation_flags(situation)
    result = {}
    for group, dept, cond, task, how, src in DEPT_TASKS:
        if cond in flags:
            rows = result.setdefault(group, {}).setdefault(dept, [])
            if not any(r["할 일"] == task for r in rows):
                rows.append({"완료": False, "할 일": task, "어떻게": how, "근거": src})

    # 집중안전점검표 항목 (점검표 파일이 docs에 있을 때)
    seen = set()
    for flag, codes in CHECK_CODES.items():
        if flag not in flags:
            continue
        for code in codes:
            if code in seen:
                continue
            item, good = check_item_info(chunks, code)
            if item is None:
                continue
            seen.add(code)
            dept = {"소방": "소방 분야", "전기": "전기 분야", "가스": "가스 분야",
                    "시설": "시설 분야", "요양시설": "요양시설 분야"}[code.split()[0]]
            result.setdefault(G_CHECK, {}).setdefault(dept, []).append(
                {"완료": False, "할 일": item, "어떻게": f"양호 기준: {good}" if good else "", "근거": f"점검표 {code}"})

    ordered = {g: result[g] for g in GROUP_ORDER if g in result}
    return ordered, flags


# ============================================================
# 4. 조각 찾기 (코드가 함)
# ============================================================
def bigrams(text):
    """띄어쓰기를 뺀 두 글자씩 묶음."""
    t = re.sub(r"\s+", "", text)
    return {t[i:i + 2] for i in range(len(t) - 1)}


def helper_words(situation):
    words = []
    for key, extra in HELPER_WORDS.items():
        if key in situation:
            words += extra
    return list(dict.fromkeys(words))


def search(chunks, situation, new_text, flags):
    """상황과 겹치는 글자가 많은 조각을 docs의 모든 매뉴얼(가온병원 가상 매뉴얼 포함)에서 고릅니다. 부서가 적힌 쪽은 항상 넣습니다."""
    pool = chunks
    # 숫자가 들어간 글자 조각(409호, 4층 등)은 엉뚱한 쪽과 겹치므로 검색에서 뺌
    q_all = {b for b in bigrams(situation + " " + " ".join(helper_words(situation))) if not re.search(r"\d", b)}
    q_new = {b for b in bigrams(new_text) if not re.search(r"\d", b)}
    scored = []
    for c in pool:
        s = bigrams(c["text"])
        scored.append((len(q_all & s) + len(q_new & s), c))   # 이번 문장은 2배
    scored.sort(key=lambda x: x[0], reverse=True)

    # 항상 넣는 쪽: 이번 문장에서 나온 조건의 쪽을 먼저, 그다음 이전 조건의 쪽 (최대 MUST_MAX개)
    new_flags = situation_flags(new_text)
    order = [f for f in ALWAYS if f in new_flags] + [f for f in ALWAYS if f in flags and f not in new_flags]
    must = []
    for f in order:
        for page in ALWAYS[f]:
            if page not in must:
                must.append(page)
    must = set(must[:MUST_MAX])
    picked = [(s, c) for s, c in scored if (c["doc"], c["printed"]) in must]
    for s, c in scored:
        if len(picked) >= TOTAL_PICK:
            break
        if (c["doc"], c["printed"]) in must:
            continue
        picked.append((s, c))
    return picked


# ============================================================
# 5. AI 부르기 (Gemini)
# ============================================================
def get_key(name):
    """.env 파일에서 값을 읽습니다 (코드에 키를 쓰지 않습니다).
    인터넷에 올린 앱(Streamlit Cloud)에서는 .env 대신 앱 설정의 Secrets에서 읽습니다."""
    try:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(BASE_DIR, ".env"))
    except ImportError:
        pass
    value = os.getenv(name, "").strip()
    if not value:
        try:
            value = str(st.secrets.get(name, "")).strip()   # Streamlit Cloud의 Secrets
        except Exception:
            value = ""
    return value


def build_prompt(situation, new_text, picked, prev_answer, depts, evac=None):
    parts = [SYSTEM_RULES, "\n[지금까지의 상황]\n" + situation, "\n[이번에 새로 말한 문장]\n" + new_text]
    if evac:
        parts.append("\n[가온병원(가상) 대피 안내 — 코드가 정한 것]\n" + "\n".join(evac))
    lines = []
    for g, dd in depts.items():
        for d, rows in dd.items():
            for r in rows:
                g_ = gaon_of(d)
                lines.append(f"- {d}: {r['할 일']} [{r['근거']}]" + (f" / 가온병원 담당: {g_}" if g_ else ""))
    parts.append("\n[화면에 나온 부서별 점검표]\n" + ("\n".join(lines) or "(없음)"))
    if prev_answer:
        parts.append("\n[직전 답]\n" + prev_answer)
    parts.append("\n[찾아온 조각]")
    for _, c in picked:
        parts.append(f"\n--- [{label(c)}] ({c['title']} · {c['unit']}) ---\n{c['text']}")
    return "\n".join(parts)


def ask_gemini(prompt):
    """Gemini를 부릅니다. 실패해도 앱이 멈추지 않도록 (답, 오류문장)을 돌려줍니다."""
    key = get_key("GEMINI_API_KEY")
    if not key:
        return None, "키를 찾지 못했습니다. app.py와 같은 폴더의 .env에 GEMINI_API_KEY가 있는지 확인하세요."
    try:
        from google import genai
    except ImportError:
        return None, "google-genai가 설치되지 않았습니다. 설치 한 줄을 다시 입력하세요."
    try:
        client = genai.Client(api_key=key)
        resp = client.models.generate_content(model=MODEL, contents=prompt)
        return resp.text, None
    except Exception as e:
        msg = str(e).replace(key, "***")
        return None, f"AI 호출 실패: {msg[:300]}"


# ============================================================
# 6. 근거 자동 대조 (코드가 함)
# ============================================================
def cited(answer):
    """답에서 [화재 15쪽], [재난응급 85~86쪽], [화재 73쪽 도표], [점검표 소방 19] 같은 근거를 뽑습니다."""
    out = set()
    for m in re.finditer(r"(화재2020|화재|재난응급)\s*([0-9][0-9\s,·~\-–]*)\s*쪽(\s*도표)?", answer):
        doc = "판독" if m.group(3) else m.group(1)
        for part in re.split(r"[,·]", m.group(2)):
            part = part.strip()
            rng = re.match(r"(\d+)\s*[~\-–]\s*(\d+)", part)
            if rng:
                a, b = int(rng.group(1)), int(rng.group(2))
                pages = range(a, b + 1) if 0 < b - a <= 20 else [a, b]
                out.update((doc, p) for p in pages)
            elif part.isdigit():
                out.add((doc, int(part)))
    for m in re.finditer(r"가상\s*매뉴얼\s*([0-9][0-9\s,·~\-–]*)\s*쪽", answer):
        for part in re.split(r"[,·]", m.group(1)):
            rng = re.match(r"\s*(\d+)\s*[~\-–]\s*(\d+)", part)
            if rng:
                out.update(("가상", q) for q in range(int(rng.group(1)), int(rng.group(2)) + 1))
            elif part.strip().isdigit():
                out.add(("가상", int(part)))
    for m in re.finditer(r"점검표\s*(요양시설|시설|소방|전기|가스)\s?(\d{2})", answer):
        out.add(("점검표", f"{m.group(1)} {m.group(2)}"))
    return sorted(out, key=str)


def check_cites(answer, picked, depts=None):
    """AI가 인용한 근거가 AI에게 보낸 내용(찾아온 조각 + 화면 표의 근거)에 있었는지 확인합니다."""
    got = set()
    for _, c in picked:
        got.add(("점검표", c["code"]) if c["doc"] == "점검표" else (c["doc"], c["printed"]))
    for dd in (depts or {}).values():
        for rows in dd.values():
            for r in rows:
                got.update(cited(r["근거"]))
    rows = []
    for doc, p in cited(answer):
        name = (f"점검표 {p}" if doc == "점검표" else f"화재 {p}쪽 도표" if doc == "판독"
                else f"가상 매뉴얼 {p}쪽" if doc == "가상" else f"{doc} {p}쪽")
        rows.append({"인용한 근거": name, "결과": "✅ 찾아온 조각에 있음" if (doc, p) in got else "⚠️ 없음"})
    ok = sum(r["결과"].startswith("✅") for r in rows)
    return rows, ok, len(rows) - ok


# ============================================================
# 7. 기록.csv
# ============================================================
LOG_COLUMNS = ["시각", "대화 번호", "이번 입력", "현재 상황", "판단한 조건", "불난 곳·대피로", "표시된 부서",
               "답", "찾아온 근거", "인용 근거", "대조 결과"]


def last_conv_no():
    if not os.path.exists(LOG_PATH):
        return 0
    try:
        df = pd.read_csv(LOG_PATH, encoding="utf-8-sig")
        return int(df["대화 번호"].max()) if len(df) else 0
    except Exception:
        return 0


def send_sheet(question, answer, source):
    """구글 시트(Apps Script 웹 앱)에 한 줄 보냅니다. 실패해도 앱은 멈추지 않고 결과 문장만 돌려줍니다."""
    url = get_key("SHEET_URL")          # .env의 SHEET_URL (코드에 주소를 쓰지 않음)
    if not url:
        return "시트 기록 안 함: .env에 SHEET_URL이 없습니다"
    # 웹 앱 주소는 'https://script.google.com/macros/s/…/exec' 모양이어야 합니다.
    # 브라우저로 열었을 때 바뀌는 'script.googleusercontent.com/…/echo?…' 주소는 임시 주소라 기록이 남지 않습니다.
    if "googleusercontent.com" in url or not url.rstrip("/").endswith("/exec"):
        return ("시트 기록 실패: SHEET_URL이 웹 앱 주소가 아닙니다. Apps Script의 배포 → 배포 관리에 있는 "
                "'https://script.google.com/macros/s/…/exec' 주소를 넣으세요")
    try:
        import requests
    except ImportError:
        return "시트 기록 실패: requests가 설치되지 않았습니다"
    try:
        r = requests.post(url, json={"question": question, "answer": answer, "source": source}, timeout=10)
        if r.status_code != 200:
            return f"시트 기록 실패: 응답 코드 {r.status_code}"
        text = r.text[:300]
        if "시트 기록용 주소" in text:   # doGet 안내문이 돌아오면 POST가 doPost에 닿지 않은 것
            return "시트 기록 실패: 웹 앱이 POST를 받지 못했습니다. Apps Script에 doPost가 있는지, 새 버전으로 배포했는지 확인하세요"
        if "<html" in text.lower() and ("로그인" in text or "sign in" in text.lower()):
            return "시트 기록 실패: 웹 앱 접근 권한이 '모든 사용자'가 아닙니다. 배포 설정을 확인하세요"
        return "시트에 기록했습니다"
    except requests.exceptions.Timeout:
        return "시트 기록 실패: 10초 안에 응답이 없습니다"
    except Exception as e:
        return f"시트 기록 실패: {str(e)[:150]}"


def write_log(row):
    # 예전 버전 app.py가 만든 기록.csv(열 구성이 다름)는 기록_이전.csv로 이름을 바꿔 둡니다
    if os.path.exists(LOG_PATH):
        try:
            with open(LOG_PATH, encoding="utf-8-sig") as f:
                header = f.readline().strip().split(",")
            if header != LOG_COLUMNS:
                old = os.path.join(BASE_DIR, f"기록_이전_{datetime.now():%m%d_%H%M%S}.csv")
                os.rename(LOG_PATH, old)
        except Exception:
            pass
    new_file = not os.path.exists(LOG_PATH)
    try:
        with open(LOG_PATH, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=LOG_COLUMNS, extrasaction="ignore")
            if new_file:
                w.writeheader()
            w.writerow(row)
        return None
    except PermissionError:
        return "기록.csv를 쓰지 못했습니다. 엑셀에서 기록.csv를 닫고 다시 입력하세요."
    except Exception as e:
        return f"기록 실패: {e}"


# ============================================================
# 화면
# ============================================================
CHECK_PATH = os.path.join(BASE_DIR, "원문대조.csv")   # ① 탭에서 팀원이 원문과 대조한 결과

# 조건 이름을 사람이 읽기 쉬운 말로
COND_LABEL = {
    "화재": "화재 (기본)", "거동": "거동 불편·침상 환자가 있을 때", "산소": "산소공급장치 환자가 있을 때",
    "야간": "야간·휴일·인력 부족", "경보고장": "비상벨·유도등이 안 될 때", "투석": "인공신장실(투석 중)",
    "복구": "화재 진압 후", "정전": "정전 (공통)", "부분정전": "부분정전", "전체정전": "전체정전",
    "다수사상자": "부상자가 많을 때", "자연재난": "지진·홍수 등", "가스": "가스 관련", "전기원인": "전기 원인 화재",
}
# 조건별 예시 상황 — ② 시나리오 훈련에 그대로 입력해 볼 수 있는 문장
COND_EXAMPLE = {
    "화재": "4층 409호에서 연기가 나", "정전": "병원 전체가 정전됐어", "부분정전": "3층 병동만 정전됐어",
    "전체정전": "병원 전체가 정전됐어", "산소": "산소공급장치 쓰는 환자가 2명 있어",
    "거동": "침상에서 못 움직이는 환자가 있어", "야간": "야간이라 근무자가 3명뿐이야",
    "경보고장": "비상벨이 울리지 않아", "투석": "인공신장실에서 투석 중이야", "복구": "불이 진화됐어",
    "다수사상자": "부상자가 10명 넘게 응급실로 실려 와", "자연재난": "지진으로 벽에 금이 갔어",
    "가스": "주방에서 가스 냄새가 나", "전기원인": "전기실 분전반에서 스파크가 튀었어",
}


def all_dept_rows(chunks):
    """모든 부서의 할 일을 상황과 관계없이 한 표로 만듭니다 (AI 없음)."""
    rows = []
    for group, dept, cond, task, how, src in DEPT_TASKS:
        rows.append({"묶음": group, "부서": dept, "언제": COND_LABEL.get(cond, cond), "조건": cond,
                     "할 일": task, "어떻게": how, "근거": src, "가온병원 담당 (가상)": gaon_of(dept)})
    seen = set()
    for cond, codes in CHECK_CODES.items():
        for code in codes:
            if code in seen:
                continue
            item, good = check_item_info(chunks, code)
            if item is None:
                continue
            seen.add(code)
            dept = {"소방": "소방 분야", "전기": "전기 분야", "가스": "가스 분야",
                    "시설": "시설 분야", "요양시설": "요양시설 분야"}[code.split()[0]]
            rows.append({"묶음": G_CHECK, "부서": dept, "언제": COND_LABEL.get(cond, cond), "조건": cond,
                         "할 일": item, "어떻게": f"양호 기준: {good}" if good else "", "근거": f"점검표 {code}",
                         "가온병원 담당 (가상)": gaon_of(dept)})
    return rows


def load_checks():
    """원문대조.csv를 읽습니다. 없으면 빈 표."""
    cols = ["부서", "할 일", "근거", "원문 일치", "메모", "확인 시각"]
    if not os.path.exists(CHECK_PATH):
        return pd.DataFrame(columns=cols)
    try:
        df = pd.read_csv(CHECK_PATH, encoding="utf-8-sig").fillna("")
        df["원문 일치"] = df["원문 일치"].astype(str).str.lower().isin(["true", "1", "o", "○"])
        return df
    except Exception:
        return pd.DataFrame(columns=cols)


def save_checks(edited, dept):
    """① 탭에서 고친 대조 결과를 원문대조.csv에 저장합니다 (같은 부서·할 일·근거는 덮어씀)."""
    old = load_checks()
    new = edited[["할 일", "근거", "원문 일치", "메모"]].copy()
    new.insert(0, "부서", dept)
    new["확인 시각"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    new = new[(new["원문 일치"]) | (new["메모"].astype(str).str.strip() != "")]   # 손댄 줄만
    key = ["부서", "할 일", "근거"]
    if len(old):
        old = old[~old.set_index(key).index.isin(edited.assign(부서=dept).set_index(key).index)]
    out = pd.concat([old, new], ignore_index=True)
    try:
        out.to_csv(CHECK_PATH, index=False, encoding="utf-8-sig")
        return None
    except PermissionError:
        return "원문대조.csv를 쓰지 못했습니다. 엑셀에서 닫고 다시 누르세요."


# 읽기 순서 묶음 — 화면에서 보기 쉽게 나눈 것이며, 매뉴얼이 정한 우선순위가 아닙니다
STAGE_OF = {
    "비상연락팀": "1. 알리기·신고·지휘", "근무자 · 상황실(방송실)": "1. 알리기·신고·지휘",
    "(야간)당직 [행정/시설]": "1. 알리기·신고·지휘", "설비과 → 책임자 보고": "1. 알리기·신고·지휘",
    "근무자": "1. 알리기·신고·지휘", "지휘통제팀": "1. 알리기·신고·지휘", "지휘통제팀 (정전)": "1. 알리기·신고·지휘",
    "재난대책본부": "1. 알리기·신고·지휘", "핫라인 담당": "1. 알리기·신고·지휘", "홍보담당자": "1. 알리기·신고·지휘",
    "의료대응 단계 판단": "1. 알리기·신고·지휘",
    "초기소화팀": "2. 불 끄기·번짐 막기", "방호안전팀": "2. 불 끄기·번짐 막기",
    "피난유도팀": "3. 환자 피난", "인공신장실": "3. 환자 피난", "경비구호팀": "3. 환자 피난",
    "출입통제 · 보안": "3. 환자 피난",
    "재난대응팀": "4. 전원 확보(정전)", "정전 단계별 운영": "4. 전원 확보(정전)",
    "응급구조팀": "5. 다친 사람 돌보기", "중증도분류팀": "5. 다친 사람 돌보기", "진료부서": "5. 다친 사람 돌보기",
    "관리부서 (인력 · 물자)": "5. 다친 사람 돌보기",
    "화재 후 복구 (소방대장 지시)": "6. 진압 후 복구",
}


def action_table(depts, prev_keys):
    """부서별 할 일을 '읽기 순서 → 누가 → 무엇을' 한 표로 펼칩니다. 이번 입력으로 새로 생긴 줄에 🆕 표시."""
    rows = []
    for g, dd in depts.items():
        for d, rs in dd.items():
            for r in rs:
                if g == G_CHECK:
                    stage = "7. 훈련 뒤 점검 (점검표)"
                elif r["할 일"] == "재난 후 복구":
                    stage = "6. 진압 후 복구"
                else:
                    stage = STAGE_OF.get(d, "기타")
                key = (d, r["할 일"])
                rows.append({"새로": "🆕" if prev_keys is not None and key not in prev_keys else "",
                             "순서 묶음": stage, "누가": d, "가온병원 담당 (가상)": gaon_of(d),
                             "무엇을": r["할 일"], "어떻게": r["어떻게"], "근거": r["근거"], "_key": key})
    df = pd.DataFrame(rows)
    if len(df):
        df = df.sort_values(["순서 묶음", "새로"], ascending=[True, False], kind="stable")
    df.attrs["first"] = prev_keys is None   # 시나리오의 첫 입력인지
    return df


def show_actions(df, key_prefix):
    """매뉴얼 기준 할 일을 순서 묶음별로 보여 줍니다 (모두 문서에서 옮긴 줄, AI 없음)."""
    if df is None or not len(df):
        st.warning("상황에서 화재·정전·부상자 등 문서에 있는 조건을 찾지 못했습니다. "
                   "예: '병실에서 연기가 나', '병원 전체가 정전됐어', '부상자가 10명 넘게 실려 와'")
        return
    new_n = int((df["새로"] == "🆕").sum())
    if new_n == 0 and not df.attrs.get("first", True):
        st.markdown(f"### 매뉴얼 기준 할 일 — 🆕 이번 입력으로 새로 생긴 일은 없습니다")
        with st.expander(f"지금까지 할 일 전체 보기 ({len(df)}개)"):
            st.dataframe(df[["순서 묶음", "누가", "가온병원 담당 (가상)", "무엇을", "어떻게", "근거"]],
                         hide_index=True, use_container_width=True)
        return
    st.markdown(f"### 매뉴얼 기준 지금 할 일 — {len(df)}개" + (f" · 🆕 이번에 새로 {new_n}개" if new_n else ""))
    st.caption("모든 줄은 매뉴얼에서 옮긴 것이고 AI가 만든 줄은 없습니다. '누가·무엇을·근거'는 진짜 매뉴얼 [화재 N쪽], "
               "'가온병원 담당'은 가상 매뉴얼 [가상 매뉴얼 N쪽]입니다. '순서 묶음'은 읽기 쉽게 나눈 것이며 매뉴얼이 정한 우선순위가 아닙니다.")
    # 두 번째 입력부터는 '이번에 새로 생긴 일'만 기본으로 보여 줌 (체크를 끄면 전체)
    only_new = st.checkbox("🆕 이번에 새로 생긴 일만 보기 (끄면 지금까지 할 일 전체)", value=True,
                           key=f"onlynew_{key_prefix}") if new_n else False
    if only_new:
        st.caption(f"지금까지 할 일 {len(df)}개 중 이번 입력으로 새로 생긴 {new_n}개만 보여 줍니다.")
    view = df[df["새로"] == "🆕"] if only_new else df
    for stage, part in view.groupby("순서 묶음", sort=True):
        body = part[["새로", "누가", "가온병원 담당 (가상)", "무엇을", "어떻게", "근거"]]
        if stage.startswith("7."):
            with st.expander(f"{stage} — {len(part)}개 (훈련이 끝난 뒤 시설 점검)"):
                st.dataframe(body, hide_index=True, use_container_width=True)
        else:
            st.markdown(f"**{stage}** — {len(part)}개")
            st.dataframe(body, hide_index=True, use_container_width=True)


def show_depts(depts, flags, key_prefix):
    """부서별 점검표를 묶음 → 부서 탭으로 보여 줍니다."""
    if not depts:
        st.warning("상황에서 화재·정전·부상자 등 문서에 있는 조건을 찾지 못했습니다. "
                   "예: '병실에서 연기가 나', '병원 전체가 정전됐어', '부상자가 10명 넘게 실려 와'")
        return
    n = sum(len(dd) for dd in depts.values())
    st.markdown(f"#### 부서별 할 일 — {n}개 부서")
    for g, dd in depts.items():
        st.markdown(f"**{g}**")
        names = list(dd.keys())
        for t, name in zip(st.tabs([f"{x} ({len(dd[x])})" for x in names]), names):
            with t:
                if g == G_POWER and any("도표" in r["근거"] for r in dd[name]):
                    st.caption("근거가 '도표'인 줄은 매뉴얼의 그림 쪽(72·73쪽)을 사람이 읽어 옮긴 것입니다.")
                if g == G_CHECK:
                    st.caption("집중안전점검 점검표(요양시설 대상) 항목 · 양호 0 · 주의 1~10 · 불량 11~30")
                st.dataframe(pd.DataFrame(dd[name]).drop(columns=["완료"]), hide_index=True,
                             use_container_width=True)


def handout_csv(depts, situation, evac=None):
    """훈련 배부 자료: 지금 상황의 대피로와 부서별 할 일을 CSV로 (부서마다 나눠 주기용)."""
    rows = [{"상황": situation, "묶음": "📍 대피 안내 (가상)", "부서": "전원", "할 일": ln, "어떻게": "",
             "근거": "화재 18, 36쪽 원칙", "훈련 때 했나(○/×)": ""} for ln in (evac or [])]
    for g, dd in depts.items():
        for d, rs in dd.items():
            for r in rs:
                rows.append({"상황": situation, "묶음": g, "부서": d, "가온병원 담당 (가상)": gaon_of(d),
                             "할 일": r["할 일"], "어떻게": r["어떻게"], "근거": r["근거"], "훈련 때 했나(○/×)": ""})
    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8-sig")


st.set_page_config(page_title="병원 화재정전 복합 상황 대응 체크리스트 어시스턴트", layout="wide")
st.title("병원 화재정전 복합 상황 대응 체크리스트 어시스턴트")
st.markdown(f"**상황별 · 시나리오별 교육용** · 예시 병원: {HOSPITAL} (지하 1층~5층, 서쪽·동쪽 구역, 계단 A·B)")
st.caption("쓰는 사람: 병원 안전관리 담당자(훈련 기획자) · 훈련 전에 시나리오와 부서별 배부 자료를 만들고, "
           "훈련 뒤에 기록을 돌아봅니다. 교육·훈련용이며 실제 상황에서는 119와 병원 공식 대응체계가 우선입니다.")

chunks, doc_rows, unit_rows, warnings = load_docs()
VP.update(virtual_pages(chunks))
for w in warnings:
    st.warning(w)
if not VP:
    st.info("docs 폴더에 가온병원(가상) 매뉴얼 PDF가 없어, 가온병원 담당·대피로에 가상 매뉴얼 쪽수가 붙지 않습니다.")

with st.sidebar:
    st.header("이 앱이 하는 일")
    st.markdown(
        "**왜:** 매뉴얼은 화재·정전·재난이 따로 쓰여 있지만 실제 위기는 겹쳐서 옵니다.\n\n"
        "**입력:** 가상 상황 한 줄씩\n\n"
        "**단계:**\n"
        "1. 조건 판단 — 코드\n"
        "2. 불난 곳 → 대피로·집결지·그림, 부서별 할 일 — 코드\n"
        "3. 관련 쪽 찾기(RAG) — 코드\n"
        "4. 매뉴얼에서 더 찾은 것 · 없는 것 설명 — **AI**\n"
        "5. 근거 쪽 대조 — 코드\n\n"
        "**출력:** 부서별 점검표 + 해설 + ✅/⚠️\n\n"
        "**기록:** 기록.csv · 원문대조.csv · 구글 시트")
    st.caption("근거: 의료기관 화재안전 매뉴얼(2022) · 재난응급의료 비상대응매뉴얼 · 집중안전점검 점검표(요양시설)")
    st.write(f"모델: `{MODEL}`")

tab1, tab2, tab3 = st.tabs(["① 기본 점검표 (AI 없음)", "② 시나리오 훈련 (AI는 해설만)", "③ 훈련 기록 (돌아보기)"])

# ------------------------------------------------------------
# 탭 1: 기본 점검표 — 문서에서 옮긴 부서별 할 일 + 팀원 원문 대조
# ------------------------------------------------------------
with tab1:
    st.markdown("### 문서에 적힌 부서별 할 일 (상황과 관계없이 전부)")
    st.caption("사람이 문서에서 옮겨 적은 표입니다. AI는 쓰지 않습니다. 팀원이 원문을 펴 놓고 한 줄씩 대조해 "
               "'원문 일치'를 체크하고, 다르면 메모를 남긴 뒤 저장하세요. 이 표가 맞아야 ② 훈련도 맞습니다.")
    all_rows = all_dept_rows(chunks)
    df_all = pd.DataFrame(all_rows)
    checks = load_checks()

    total = len(df_all)
    ok_n = int(checks["원문 일치"].sum()) if len(checks) else 0
    memo_n = int((checks["메모"].astype(str).str.strip() != "").sum()) if len(checks) else 0
    m1, m2, m3 = st.columns(3)
    m1.metric("전체 할 일", f"{total}개")
    m2.metric("원문 대조 완료", f"{ok_n}개", f"{ok_n / total:.0%}" if total else None)
    m3.metric("메모(다름·의문)", f"{memo_n}개")
    if total:
        st.progress(min(ok_n / total, 1.0))

    c1, c2 = st.columns([1, 2])
    group = c1.radio("묶음", [g for g in GROUP_ORDER if g in set(df_all["묶음"])])
    depts_in = list(dict.fromkeys(df_all[df_all["묶음"] == group]["부서"]))
    dept = c2.selectbox("부서", depts_in)
    view = df_all[(df_all["묶음"] == group) & (df_all["부서"] == dept)].copy()

    if group == G_POWER:
        st.caption("근거가 '도표'인 줄은 매뉴얼의 그림 쪽(72·73쪽)을 사람이 읽어 옮긴 것입니다. 원문과 꼭 대조하세요.")
    if group == G_CHECK:
        st.caption("집중안전점검 점검표(요양시설 대상)의 항목입니다. 점수: 양호 0 · 주의 1~10 · 불량 11~30")

    # 저장된 대조 결과를 불러와 붙이기
    mine = checks[checks["부서"] == dept] if len(checks) else checks
    view = view.merge(mine[["할 일", "근거", "원문 일치", "메모"]], on=["할 일", "근거"], how="left") \
        if len(mine) else view.assign(**{"원문 일치": False, "메모": ""})
    view["원문 일치"] = view["원문 일치"].fillna(False).astype(bool)
    view["메모"] = view["메모"].fillna("")

    edited = st.data_editor(view[["원문 일치", "언제", "할 일", "어떻게", "근거", "가온병원 담당 (가상)", "메모"]], hide_index=True,
                            use_container_width=True, disabled=["언제", "할 일", "어떻게", "근거", "가온병원 담당 (가상)"],
                            key=f"chk_{group}_{dept}")
    if st.button("이 부서 대조 결과 저장"):
        err = save_checks(edited, dept)
        if err:
            st.error(err)
        else:
            st.success("원문대조.csv에 저장했습니다")
            st.rerun()

    examples = [COND_EXAMPLE[c] for c in dict.fromkeys(view["조건"]) if c in COND_EXAMPLE]
    if examples:
        st.markdown("**이 부서가 나오는 상황 — ②에 입력해 보세요:** " + " · ".join(f"「{e}」" for e in examples))

    with st.expander("부서별 할 일 수 · 전체 표 내려받기"):
        cnt = df_all.groupby(["묶음", "부서"]).size().rename("할 일 수").reset_index()
        st.bar_chart(cnt, x="부서", y="할 일 수", color="묶음")
        st.download_button("전체 점검표 CSV", df_all.drop(columns=["조건"]).to_csv(index=False).encode("utf-8-sig"),
                           file_name="부서별_전체_점검표.csv", mime="text/csv")

    with st.expander(f"{HOSPITAL} 층별 대피로 한눈에 보기"):
        st.caption("층·구역·계단·집결지는 가상 설정이며, 불이 난 반대편으로 피하는 원칙은 화재 매뉴얼 근거입니다 [화재 18, 36쪽].")
        st.markdown(section_svg(None), unsafe_allow_html=True)
        route_rows = []
        for f in (5, 4, 3, 2, 1, 0):
            for z in ("W", "E"):
                r = route_for(f, z)
                route_rows.append({"불이 난 곳": f"{FLOOR_NAME[f]} {'서쪽' if z == 'W' else '동쪽'} ({FLOOR_PLAN[f][z + '_name']})",
                                   "그 층 사람": r["move"], "내려가는 길": r["down"], "집결지": r["assembly"],
                                   "주의": " / ".join(r["notes"])})
        st.dataframe(pd.DataFrame(route_rows), hide_index=True, use_container_width=True)

    with st.expander("근거 문서 읽기 상태 (RAG 확인용)"):
        if not doc_rows:
            st.error("docs 폴더에 문서가 없습니다. C:\\GenAI_W12\\docs 안에 PDF와 txt를 넣으세요.")
        else:
            st.metric("검색 조각 수", f"{len(chunks)}개")
            st.dataframe(pd.DataFrame(doc_rows), use_container_width=True, hide_index=True)

# ------------------------------------------------------------
# 탭 2: 시나리오 훈련 — 상황을 한 줄씩 → 부서별 할 일(코드) + 해설(AI)
# ------------------------------------------------------------
with tab2:
    if "messages" not in st.session_state:
        st.session_state.messages = []
        st.session_state.situation = []
        st.session_state.prev_answer = ""
        st.session_state.prev_keys = None
        st.session_state.conv_no = last_conv_no() + 1

    c1, c2 = st.columns([4, 1])
    c1.info("훈련 시나리오를 한 줄씩 이어서 입력하세요. 불난 곳(층·호실·부서)을 넣으면 대피로와 그림이 나옵니다. 예: 4층 409호에서 연기가 나 → 병원 전체가 정전됐어 → "
            "산소공급장치 쓰는 환자가 2명 있어 → 부상자가 10명 넘게 응급실로 실려 와"
            f"  ·  시나리오 번호 {st.session_state.conv_no}  ·  입력과 답은 기록.csv에 남습니다")
    if c2.button("새 시나리오"):
        st.session_state.messages = []
        st.session_state.situation = []
        st.session_state.prev_answer = ""
        st.session_state.prev_keys = None
        st.session_state.conv_no = max(last_conv_no(), st.session_state.conv_no) + 1
        st.rerun()

    for i, m in enumerate(st.session_state.messages):
        with st.chat_message(m["role"]):
            if m.get("steps"):
                st.caption(m["steps"])
            if m.get("depts") is not None:
                show_evac(m.get("loc"), f"old{i}")
                show_actions(m["actions"], f"old{i}")
                with st.expander("부서별로 나눠 보기"):
                    show_depts(m["depts"], m["flags"], f"old{i}")
                st.download_button("이 단계 부서별 배부 자료 (CSV)", m["handout"],
                                   file_name=f"배부자료_시나리오{st.session_state.conv_no}_{i}.csv",
                                   mime="text/csv", key=f"dl_{i}")
                st.markdown("#### AI 보충 — 새로 생긴 일 · 매뉴얼에서 더 찾은 것 · 매뉴얼에 없는 것")
            st.markdown(m["content"])
            if m.get("check"):
                st.caption(m["check"])

    new_text = st.chat_input("시나리오 다음 상황을 입력하세요")
    if new_text and not chunks:
        st.error("docs 폴더에 문서가 없어 찾을 수 없습니다.")
    elif new_text:
        st.session_state.situation.append(new_text)
        situation = " ".join(st.session_state.situation)
        st.session_state.messages.append({"role": "user", "content": new_text})
        with st.chat_message("user"):
            st.markdown(new_text)

        with st.chat_message("assistant"):
            # 단계 1·2 (코드): 조건 판단 → 부서별 할 일
            depts, flags = dept_checklist(situation, chunks)
            # 단계 2-1 (코드): 가온병원(가상) 불난 곳 → 대피로·집결지
            loc = fire_location(st.session_state.situation)   # 불·연기가 나온 문장에서만 불난 곳을 찾음 (환자 위치와 헷갈리지 않게)
            evac = evac_lines(loc)
            # 단계 3 (코드): 관련 쪽 찾기
            picked = search(chunks, situation, new_text, flags)
            # 가온병원(가상) 매뉴얼에서 이 상황에 맞는 쪽을 꼭 넣음
            #   불난 곳 → 대피 경로·특수 구역 / 화재 → 자위소방대 편성 / 정전 → 정전 대응 / 부상자 많음 → 부상자
            want_keys = []
            if loc:
                want_keys += ["대피", "특수"]
            if "화재" in flags:
                want_keys.append("편성")
            if "정전" in flags:
                want_keys.append("정전")
            if "다수사상자" in flags:
                want_keys.append("부상자")
            want = {pg for k in want_keys for pg in VP.get(k, [])}
            for c in chunks:
                if c["doc"] == "가상" and c["printed"] in want and all(c is not p for _, p in picked):
                    picked.append((0, c))
            found = ", ".join(label(c) for _, c in picked)
            # 단계 4 (AI): 해설
            prompt = build_prompt(situation, new_text, picked, st.session_state.prev_answer, depts, evac)
            with st.spinner("관련 쪽을 찾아 해설을 만드는 중..."):
                answer, err = ask_gemini(prompt)

            cond_txt = ", ".join(COND_LABEL.get(f, f) for f in sorted(flags)) or "없음"
            steps = (f"① 조건 판단(코드): {cond_txt}  →  ② 대피로·부서별 할 일(코드)  →  ③ 관련 쪽 {len(picked)}개(코드)  →  "
                     f"④ 보충 설명(AI) {'실패' if err else '완료'}  →  ⑤ 근거 대조(코드)")
            st.caption(steps)

            show_evac(loc, f"new{len(st.session_state.messages)}")
            actions = action_table(depts, st.session_state.get("prev_keys"))
            show_actions(actions, f"new{len(st.session_state.messages)}")
            with st.expander("부서별로 나눠 보기"):
                show_depts(depts, flags, f"new{len(st.session_state.messages)}")
            handout = handout_csv(depts, situation, evac)
            st.download_button("이 단계 부서별 배부 자료 (CSV)", handout,
                               file_name=f"배부자료_시나리오{st.session_state.conv_no}.csv", mime="text/csv",
                               key=f"dl_new_{len(st.session_state.messages)}")

            st.markdown("#### AI 보충 — 새로 생긴 일 · 매뉴얼에서 더 찾은 것 · 매뉴얼에 없는 것")
            st.caption("AI는 docs의 매뉴얼(가온병원 가상 매뉴얼 포함)에서 찾아온 조각만 보고 쓰고, 근거가 없으면 '문서에 근거 없음'이라고 답합니다. "
                       "진짜 매뉴얼은 [화재 N쪽], 가상 매뉴얼은 [가상 매뉴얼 N쪽]으로 표기합니다. 근거는 아래 ⑤에서 코드가 다시 대조합니다.")
            with st.expander("찾아온 쪽 보기 (RAG)"):
                st.dataframe(pd.DataFrame([{"근거": label(c), "문서": c["title"], "점수": s,
                                            "앞부분": c["text"][:200].replace("\n", " ")} for s, c in picked]),
                             use_container_width=True, hide_index=True)
            with st.expander("AI에게 보낸 내용 보기"):
                st.text(prompt)

            if err:
                st.warning(err + " — 위 부서별 할 일 표는 AI 없이 만든 것이라 그대로 쓸 수 있습니다.")
                answer_text, check_line, cites, result = f"(AI 해설 없음: {err})", "", "", "AI 호출 실패"
            else:
                st.markdown(answer)
                # 단계 5 (코드): 근거 대조
                rows, ok, bad = check_cites(answer, picked, depts)
                check_line = f"⑤ 근거 대조: 인용 {len(rows)}개 중 ✅ {ok}개 · ⚠️ {bad}개 (⚠️ = AI에게 보내지 않은 쪽을 인용)"
                st.caption(check_line)
                if rows:
                    with st.expander("근거 대조 결과 보기"):
                        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
                answer_text, cites, result = answer, ", ".join(r["인용한 근거"] for r in rows), f"✅{ok} ⚠️{bad}"
                st.session_state.prev_answer = answer

            log_err = write_log({
                "시각": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "대화 번호": st.session_state.conv_no,
                "이번 입력": new_text,
                "현재 상황": situation,
                "판단한 조건": ", ".join(sorted(flags)),
                "불난 곳·대피로": " / ".join(evac),
                "표시된 부서": ", ".join(f"{d}({len(r)})" for dd in depts.values() for d, r in dd.items()),
                "답": answer_text,
                "찾아온 근거": found,
                "인용 근거": cites,
                "대조 결과": result,
            })
            st.caption(log_err or "기록.csv에 한 줄 남겼습니다")

            # 구글 시트에도 한 줄 (question = [시나리오 번호] 이번 입력 / source = 찾아온 근거 / 대조 결과)
            sheet_msg = send_sheet(f"[{st.session_state.conv_no}] {new_text}", answer_text,
                                   f"{' / '.join(evac[:4])} | {found} / {result}" if evac else f"{found} / {result}")
            st.caption(sheet_msg)

        st.session_state.prev_keys = set(actions["_key"]) if len(actions) else set()
        st.session_state.messages.append({"role": "assistant", "content": answer_text, "check": check_line,
                                          "depts": depts, "flags": flags, "steps": steps, "handout": handout,
                                          "actions": actions, "loc": loc})

# ------------------------------------------------------------
# 탭 3: 훈련 기록 — 시나리오별로 돌아보기
# ------------------------------------------------------------
with tab3:
    if not os.path.exists(LOG_PATH):
        st.write("아직 기록이 없습니다. ② 시나리오 훈련에서 상황을 입력하면 여기에 쌓입니다.")
    else:
        try:
            log = pd.read_csv(LOG_PATH, encoding="utf-8-sig").fillna("")
            ok_sum = log["대조 결과"].astype(str).str.extract(r"✅(\d+)")[0].fillna(0).astype(int).sum()
            bad_sum = log["대조 결과"].astype(str).str.extract(r"⚠️(\d+)")[0].fillna(0).astype(int).sum()
            fail = (log["대조 결과"] == "AI 호출 실패").sum()
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("시나리오", f"{log['대화 번호'].nunique()}개")
            m2.metric("입력한 상황", f"{len(log)}줄")
            m3.metric("근거 인용 ✅ / ⚠️", f"{ok_sum} / {bad_sum}")
            m4.metric("AI 호출 실패", f"{fail}번")
            st.caption("⚠️는 AI가 받지 않은 쪽을 인용한 것(생성 실패 후보)입니다. 해당 줄을 원문과 대조해 까닭을 적으세요.")

            no = st.selectbox("시나리오 번호", sorted(log["대화 번호"].unique(), reverse=True))
            one = log[log["대화 번호"] == no]
            st.markdown("**흐름:** " + " → ".join(one["이번 입력"].astype(str)))
            st.dataframe(one[[c for c in ["시각", "이번 입력", "판단한 조건", "불난 곳·대피로", "표시된 부서", "대조 결과"] if c in one.columns]],
                         use_container_width=True, hide_index=True)
            with st.expander("AI 해설 전문 보기"):
                for _, r in one.iterrows():
                    st.markdown(f"**{r['이번 입력']}**")
                    st.markdown(str(r["답"]))
                    st.divider()
            with open(LOG_PATH, "rb") as f:
                st.download_button("기록.csv 내려받기", f.read(), file_name="기록.csv", mime="text/csv")
        except Exception as e:
            st.warning(f"기록.csv를 읽지 못했습니다: {e}")
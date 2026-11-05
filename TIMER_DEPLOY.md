# 스탠바이미 종료 시각 타이머 배포

이 브랜치의 `stanbyme_timer/app.py`를 **새 Streamlit 앱**으로 배포합니다.
기존 심사 앱의 배포 설정과 main 브랜치는 바꾸지 않습니다.

Streamlit Community Cloud 관리 화면에서 Create app을 선택하고 입력합니다.

- Repository: `hiteuna/A`
- Branch: `stanbyme-deadline-timer`
- Main file path: `stanbyme_timer/app.py`
- Python: 3.12

Deploy가 완료되면 Streamlit이 실제 접속 주소를 발급합니다.
앱 이름이나 주소는 배포 완료 전 확정되지 않습니다.

스탠바이미를 와이파이에 연결하고 브라우저에서 발급된 주소를 엽니다.
행사일·종료 시각을 설정하고 시작합니다. 설정 버튼으로 시간 변경,
±5분·+10분 조정, 10초 리허설, 가로/세로 회전이 가능합니다.

각 기기의 설정은 해당 브라우저에 저장되며 다른 기기와 동기화되지 않습니다.
기기의 현재 시각이 정확한지 확인하고 화면을 켜둡니다.
실제 스탠바이미 1세대의 브라우저·전체화면 작동은 기기에서 확인해야 합니다.

`timer.html`은 검증한 타이머를 CSS·JavaScript까지 한 파일로 묶은 버전입니다.

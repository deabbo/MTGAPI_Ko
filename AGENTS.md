# 작업 지침

- 한국어로 설명한다. 원본 .mtga는 읽기 전용이다. DB, 토큰, Wrangler 상태 파일을 커밋하지 않는다.
- Worker는 src/index.js, 스냅샷은 cards_data_for_api.json이다. 이전 Flask 서버와 TTS의 호환 경로 및 필드를 유지한다.
- 변경 후 python -m unittest discover -s test, npm test, npm run build를 실행한다. 로컬 DB가 있으면 생성기 변경 시 python data_modifier.py --check로 비교한다.
- TTS_script.lua는 오브젝트 스크립트다. tabletop-simulator 연결과 테이블 상태를 확인하고 테스트 저장본에서 검증한다.
- main 푸시가 운영 배포로 이어질 수 있다. 배포 이력과 검사 결과를 구분해 보고한다.

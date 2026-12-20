# MTGAPI_Ko

MTG Arena의 로컬 SQLite 데이터에서 한국어 카드 스냅샷을 생성한다. Cloudflare Worker가 이 파일을 읽고 Tabletop Simulator의 오브젝트 스크립트가 조회한다.

## 개발

Python 3.11 이상과 Node.js 22.17 이상을 사용한다. 아래 명령은 저장소 루트 기준이다. Windows PowerShell에서 npm 실행이 제한되면 npm.cmd를 쓴다.

```sh
npm ci
python -m unittest discover -s test
npm test
npm run build
npm run dev
```

로컬 서버에서 `/translate?search_value=Crash%20of%20Rhinos` 또는 `/translate?card_name=코뿔소의%20돌진`을 조회한다. 영문은 대소문자를 무시하고 한국어는 정확히 일치해야 한다. 중복된 이름은 첫 행을 반환한다. 미조회도 HTTP 200과 error 필드를 반환한다. TTS 호환을 위해 annotationed_text 철자를 유지한다.

- src/index.js가 배포 대상이다. TTS_script.lua는 별도로 게임에서 검증한다.
- MTGAPI_ko.py와 requirements.txt는 이전 Flask 서버용이다. 기존 GitHub raw 경로를 유지하기 위해 JSON을 루트에 둔다.

## 데이터 갱신

1. Raw_CardDatabase_*.mtga와 Raw_ClientLocalization_*.mtga를 각각 하나씩 로컬에 둔다. Git에 추가하지 않는다.
2. `python data_modifier.py --check`로 현재 JSON과 비교한다. 새 데이터라면 차이가 발생할 수 있다.
3. `python data_modifier.py`로 cards_data_for_api.json을 교체한다. 입력이 여러 개면 `--cards 경로 --client 경로`로 지정한다. 별도 결과는 `--output 경로.json`으로 만든다.
4. 변경된 카드 수, 번역, 누락을 검토한 뒤 검사를 재실행하고 JSON을 커밋한다. CI는 원본 DB에 접근하지 않는다.

## 배포

[GitHub Actions 저장소 시크릿](https://github.com/deabbo/MTGAPI_Ko/settings/secrets/actions)에 CLOUDFLARE_ACCOUNT_ID와 CLOUDFLARE_API_TOKEN을 등록한다. 토큰은 대상 계정에만 Workers Scripts 편집 권한을 부여한다. [Cloudflare 설정 안내](https://developers.cloudflare.com/workers/ci-cd/external-cicd/github-actions/)

PR에서는 테스트와 번들 검사만 실행한다. main에 Worker, 데이터, 생성기, 테스트 또는 워크플로 변경을 푸시하면 검사 후 mtgapi-ko에 배포한다. 시크릿이 없으면 경고를 남기고 배포를 건너뛴다. 등록 후 Actions → Worker → Run workflow에서 main을 선택해 첫 배포를 시작한다. 실패 시 Cloudflare의 기존 배포 버전으로 복구하고 원인 커밋을 수정한다.

## 플랫폼 통합 방향

현재 스냅샷은 영문 이름으로 중복 인쇄본을 합치므로 개별 Arena 레코드의 교정 원본으로 쓰기에 적합하지 않다. 향후 카드와 클라이언트 교정을 구분하고 대상 ID, 원문, 교정문, 적용 버전을 관리한다. 같은 교정에서 TTS 조회용 JSON과 데스크톱·Android용 패치 파일을 별도로 생성한다. 패처는 원문 일치와 복원 가능성을 확인한 후 적용한다. 이 단계에서는 기존 패처의 배포 경로를 유지한다.

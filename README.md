# MTGAPI_Ko

Arena 원본에서 정규화한 한영 데이터를 보존하고 교정본으로 API와 패처를 운영한다. Python 3.11 이상, Node.js 22.17 이상에서 실행한다.

## 교정 작업

1. 카드 문구는 [cards.json](corrections/cards.json)의 숫자 LocId, 기본 문구 Formatted_0, 게임 표시용 Formatted_1을 편집한다. Formatted_1이 비면 패처가 기본 문구를 사용한다. API는 기본 문구를 사용한다.
2. UI와 능력 설명은 [client.json](corrections/client.json)의 Key와 KoKR을 편집한다. 같은 ID나 키는 하나만 허용한다. [keywords.json](corrections/keywords.json)은 패처의 잠행·사라짐 규칙을 API에서 재현한다. 이 두 규칙 자체를 바꾸면 별도 패처 코드도 동기화해야 한다.
3. 저장소 루트에서 아래 명령을 실행한다. 교정 파일과 갱신된 cards_data_for_api.json을 같은 커밋으로 올린다. GitHub 웹에서 교정 파일만 바꾸면 스냅샷 일치 검사가 실패할 수 있다.

```sh
npm ci
python data_modifier.py
python -m unittest discover -s test
npm test
npm run build
npm run dev
```

데스크톱과 Android 패처 소스는 main의 corrections/cards.json과 corrections/client.json을 읽는다. 기존 배포 바이너리는 업데이트 전까지 이전 주소를 사용한다. Drive 이관 때 중복 카드 912452와 빈 항목 595534를 제외했다. sparkyIntroExplorer_02는 영문 원문과 일치하는 마지막 번역을 유지했다. 첫 번역은 _01과 같다.

## 원본 갱신

게임에서 복사한 Raw_CardDatabase_*.mtga와 Raw_ClientLocalization_*.mtga를 그대로 사용한다. 같은 종류에 Original_Raw_*가 있으면 우선한다. 후보가 여러 개거나 다른 파일을 선택하려면 `python data_modifier.py --extract --cards 카드파일.mtga --client UI파일.mtga`로 지정한다. 파일명만으로 패치 여부를 판단할 수 없으므로 출력되는 파일명을 확인한다. DB는 Git에 추가하지 않는다.

- `python data_modifier.py --extract`로 원본을 읽고 data/base 및 API 스냅샷을 갱신한다. `--extract --check`는 추적 파일을 덮어쓰지 않고 대조한다.
- [data/base](data/base)에는 인쇄본별 카드와 능력 ID, 관련 한영 텍스트, 주석 및 교정 대상 UI가 JSON Lines 형식으로 들어 있다. 새 교정 대상이 이 범위 밖이면 먼저 교정을 추가하고 원본에서 다시 추출한다.
- 원본 없이도 `python data_modifier.py`로 Git의 기본 데이터에서 두 버전을 생성한다. build/original.jsonl과 build/corrected.jsonl은 arena_id 순서로 비교할 수 있다. 전체 UI 원본은 추출 시 build/client.original.jsonl에만 보관하며 build/client.corrected.jsonl은 API용으로 선별한 UI와 키워드만 포함한다.
- 원문이 바뀌면 같은 LocId라도 기존 교정이 맞는지 재검토한다. 교정이 가리키는 ID가 없어지면 빌드가 중단된다.

## API

| 경로 | 조회 기준 | 결과 |
| --- | --- | --- |
| /v2/cards?arena_id=91679 | 인쇄본 ID | 한영 교정본 |
| /v2/cards?name_en=Manifold%20Mouse | 대소문자 무시 | 첫 인쇄본 |
| /v2/cards?name_ko=코뿔소의%20돌진 | 한글 이름 일치 | 첫 인쇄본 |
| /translate?search_value=Crash%20of%20Rhinos | 기존 TTS | 한국어 교정본 |
| /translate?card_name=코뿔소의%20돌진 | 기존 TTS | 한국어 교정본 |

v2는 arena_id, set_code, mana_value, power, toughness와 en, ko 객체를 반환한다. 각 언어에는 name, type, subtype, rules_text, flavor_text, rarity, color가 있다. ko.annotated_rules_text는 TTS 주석을 포함한다. 한국어가 없는 문구에는 영문을 사용한다. 미조회는 v2에서 404, 기존 경로에서 200과 error다. 기존 search_value, card_name, annotationed_text 등은 호환 경로와 Flask용 스냅샷에만 유지한다.

능력 주석은 영문 능력명과 숫자 변형을 기준으로 찾는다. 일반 문장 안의 단어는 매칭하지 않는다. 모호한 문장과 해결하지 못한 자리표시자에는 주석이 생략될 수 있다.

## 배포

PR은 검사만 수행한다. main 관련 변경과 수동 실행은 검사 후 mtgapi-ko에 배포한다. [Actions 시크릿](https://github.com/deabbo/MTGAPI_Ko/settings/secrets/actions)에 CLOUDFLARE_API_TOKEN과 CLOUDFLARE_ACCOUNT_ID가 모두 필요하다. 비어 있으면 배포를 건너뛴다. [Actions 실행](https://github.com/deabbo/MTGAPI_Ko/actions/workflows/worker.yml)에서 verify와 deploy를 각각 확인한다.

Worker는 이름과 ID 색인만 번들에 넣고 교정 카드를 64개 단위로 [Workers Static Assets](https://developers.cloudflare.com/workers/static-assets/binding/)에 배포한다. 조회 시 ASSETS 바인딩으로 한 파일을 읽는다. build/assets는 자동 생성 전용이다. MTGAPI_ko.py 및 requirements.txt는 이전 Flask 서버용이다.

# iPark 스마트홈 앱 연동 가이드 / iPark Smarthome App Integration Guide

> 이 옵션은 예전 iPark 앱 서버를 아직 쓰는 단지용이에요. HDC는 이런 서버를 스마트홈 2.0으로 옮기거나 닫고 있어요. 단지가 2.0으로 옮겼다면 [IPARK 스마트홈 연동 가이드](./center.md)의 2.0을 보세요.  
> *This option is for complexes still on the old iPark app server. HDC is moving these servers to Smart Home 2.0 or shutting them down. If your complex has moved to 2.0, see version 2.0 in the [IPARK Smart Home integration guide](./center.md).*

안드로이드 [iPark 스마트홈 앱](https://play.google.com/store/apps/details?id=com.mobiletalk.iparkhomenet)과 같은 방식으로 단지 서버와 통신해요. 하드웨어 없이 앱 아이디와 비밀번호로 로그인해요.  
*Talks to the complex's server the same way the Android [iPark Smarthome app](https://play.google.com/store/apps/details?id=com.mobiletalk.iparkhomenet) does. No hardware; you sign in with your app ID and password.*


## 언제 이 옵션을 선택해야 하나요? / When should I pick this option?

안드로이드 iPark 스마트홈 앱이 지금도 작동하는 단지에서 선택하세요. 앱이 작동하지 않는다면 단지가 2.0으로 옮겼을 가능성이 커요.  
*Pick it if the Android iPark Smarthome app still works at your complex. If the app no longer works, your complex has probably moved to 2.0.*

## 1단계: 통합구성요소 추가 / Step 1: Add the integration

1. **기기 및 서비스 → 통합구성요소 추가하기**에서 **BESTIN**을 검색하세요.  
   ***Devices & Services → Add Integration → search for `BESTIN`.***
2. 메뉴에서 **iPark 스마트홈 앱 / iPark Smarthome App** 항목을 고르세요.  
   *Pick **iPark Smarthome App** from the menu.*

## 2단계: 단지 선택 / Step 2: Pick your complex

i-parklife.com에 등록된 60여 개 단지의 목록에서 단지 이름을 고르세요(예: `서울 예시`). 목록에 없으면 **직접 입력**을 고르고 단지 서버의 IP를 입력하세요. 나머지 항목은 비워 둬도 돼요.  
*Pick your complex from the list of about 60 registered with i-parklife.com (e.g. `서울 예시`). If it isn't there, choose **Enter manually** and type the complex server's IP. The other fields can stay empty.*

## 3단계: 로그인 / Step 3: Sign in

iPark 스마트홈 앱에서 사용하는 아이디와 비밀번호를 입력하세요. 토큰이나 UUID는 필요 없어요.  
*Enter the ID and password you use in the iPark Smarthome app. No token or UUID is needed.*

## 지원되는 기기 / Supported devices

| 기기 / Device | 동작 / Behavior |
|---|---|
| 거실 조명, 각실 조명 / Living-room and per-room lights | 켜기, 끄기 / On, off |
| 콘센트 / Outlets | 켜기, 끄기, 대기전력 자동 차단 / On, off, standby cutoff |
| 난방 / Heating | 방별 켜기, 끄기, 설정 온도(1°C 단위) / Per-room on, off, setpoint (1 °C steps) |
| 가스 밸브 / Gas valve | 닫기 전용 / Close only |
| 환기 / Ventilation | 켜기, 끄기, 풍량(약, 중, 강) / On, off, speed (low, mid, high) |
| 외출 모드 / Away mode | 상태만 표시 / Status only |
| 도어락 / Door lock | 상태만 표시. 앱에서도 제어할 수 없어요. / Status only; the app can't control it either. |
| 에너지 사용량 / Energy use | 전기, 가스, 난방, 온수, 수도의 이번 달 사용량과 평균(`neighbor avg`) / This month's electricity, gas, heating, hot water and water, with the average (`neighbor avg`) |

## 의도적으로 제외된 항목 / Intentionally skipped

앱에 있는 공지사항, 게시판, 설문조사, 방문자 확인, 택배 정보, 일기예보는 가져오지 않아요.  
*The app's notices, boards, polls, visitor logs, parcel information and weather forecast are not included.*

## 동작 원리 (요약) / How it works (in brief)

- **읽는 간격**: 조명, 환기, 외출 모드, 도어락은 60초마다(옵션에서 변경 가능), 난방은 켜진 방은 5분, 꺼진 방은 30분마다, 에너지는 매시 10분에 읽어요.  
  ***How often it reads**: lights, ventilation, away mode and door lock every 60 seconds (changeable in the options); heating every 5 minutes for a room that is on and every 30 for one that is off; energy at 10 past each hour.*
- **없는 기기**: 연속으로 5번 응답하지 않은 기기나 방은 약 1시간에 한 번만 다시 확인해요.  
  ***Missing devices**: a device or room that fails 5 times in a row is checked only about once an hour.*
- **서버 장애**: 5분마다 다시 시도하고, HA 알림을 띄워요.  
  ***Server outage**: it retries every 5 minutes and raises an HA notification.*
- **요청 형식**: 앱처럼 `/webapp/data/...` 주소를 사용하고, 모든 요청에 `X-Requested-With: XMLHttpRequest` 헤더를 넣어요. 이 헤더가 없으면 서버가 명령을 처리하지 않고 `result="timeout"`만 돌려줘요.  
  ***Request format**: like the app, it uses `/webapp/data/...` URLs and sends `X-Requested-With: XMLHttpRequest` on every request. Without that header the server ignores the command and just returns `result="timeout"`.*

## 알려진 제한 사항 / Known limitations

단지마다 서버와 월패드 버전이 달라서 일부 기기는 작동하지 않을 수 있어요. 예를 들어 이 방식을 시험한 집에서는 가스 밸브가 응답하지 않았어요(`result="fail"`).  
*Server and wallpad versions differ between complexes, so some devices may not work. In the home where this was tested, for example, the gas valve didn't respond (`result="fail"`).*

## 문제 신고 / Reporting a problem

1. **설정 > 기기 및 서비스 > BESTIN > ⚙ (톱니바퀴) > 문제 신고**를 고르고, 무엇이 안 되는지 적으세요(비워 둬도 돼요).  
   *Settings > Devices & services > BESTIN > ⚙ (gear icon) > Report a problem, and describe what is not working (optional).*
2. 다음 화면에서 **진단 파일 내려받기**를 누른 뒤 **GitHub 이슈 열기**를 여세요. 버전, 연결 방식, 장치별 마지막 응답, 최근 오류가 미리 채워져 있어요.  
   *On the next screen, click **Download the diagnostics file**, then **Open the GitHub issue**. The version, connection type, last reply per device and recent errors are filled in.*
3. 내려받은 파일을 이슈에 끌어다 놓고, 내용을 확인한 뒤 제출해 주세요. 내려받기 링크가 안 되면 **BESTIN > ⋮ (점 세 개) > 진단 다운로드**로 받을 수 있어요.  
   *Drag the downloaded file into the issue, review it, then submit. If the download link fails, use **BESTIN > ⋮ (three dots) > Download diagnostics**.*

비밀번호, 아이디, IP, 좌표, 세션, 동·호수는 가려져요. 단지 코드와 이름은 단지별 서버 차이를 구분하려고 남겨요. BESTIN은 아무것도 자동으로 보내지 않아요.  
*Passwords, IDs, IPs, coordinates, sessions and your unit number are hidden. The complex code and name stay, to tell one complex's server from another. BESTIN never sends anything by itself.*

설정 단계에서 오류가 나면 양식에 실제 오류와 신고 링크가 함께 표시돼요.  
*If setup itself fails, the form shows the actual error with a report link.*

<details>
<summary>디버그 로그를 요청받았을 때 / If you are asked for a debug log</summary>

`configuration.yaml`에 아래를 추가하고 HA를 다시 시작한 뒤, 문제를 다시 일으키고 로그를 이슈에 붙여 주세요.  
*Add this to `configuration.yaml`, restart HA, reproduce the problem and paste the log into the issue.*

```yaml
logger:
  default: info
  logs:
    custom_components.bestin: debug
```

</details>

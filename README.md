# Acortube 홍보 사이트

사이트 주소: **https://acortube.github.io**

[Acortube](https://github.com/FORMAT-Hyun/Acortube) (Windows · macOS)와 [Acortube Mobile](https://github.com/FORMAT-Hyun/Acortube-Mobile) (Android)를 알리는 한 페이지짜리 사이트예요.
[FORMAT_hyun 소개 사이트](https://format-hyun.github.io)와 같은 픽셀 게임 스타일에, Acortube 앱의 빨강 색을 썼어요.

- `index.html`: 사이트 전체 (HTML, CSS, JS 한 파일)
- `images/`: Acortube 아이콘, 캐릭터 그림

## 로컬에서 보기

```
python -m http.server 8124
```

그리고 http://localhost:8124 를 열어요.

## 새 버전이 나오면

`index.html`에서 `v0.2.1`을 찾아 바꿔요 (한국어 본문 1곳, 영어 `EN` 사전 1곳).
다운로드 버튼은 항상 GitHub Releases의 `latest`로 가서 따로 고칠 필요가 없어요.

## 트레일러 영상

`videos/acortube-trailer.mp4` (32초, 1920×1080, 음악·효과음 포함)는 `trailer/make_trailer.py`가 만들어요.
화면은 Pillow로 한 장씩 그리고, 음악은 사각파·삼각파로 직접 합성해요. 고친 뒤 다시 만들려면:

```
pip install pillow
python trailer/make_trailer.py
```

ffmpeg와 Galmuri11 글꼴이 설치돼 있어야 해요. 포스터 그림 `images/trailer-poster.jpg`도 같이 만들어져요.
특정 장면만 미리 보려면 `python trailer/make_trailer.py --preview 폴더 8.5 15.0`처럼 시각(초)을 넣어요.

글꼴은 [Galmuri](https://github.com/quiple/galmuri)를 써요.

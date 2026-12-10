# 雪マジMAP 26-27

雪マジ対象スキー場(130か所)を地図で見る自分用のWebアプリです。

- 現在地(GPS)または金沢市米泉町からの所要時間・交通費の目安
- 選んだ日に雪マジが無料で使えるか
- 積雪・滑走状況・コース数(GitHub Actionsが1日3回自動で取得)
- 岐阜・長野・新潟に絞る、積雪順・交通費順の並べ替え、お気に入り、メモ

## ファイル構成

```
index.html                      アプリ本体(GitHub Pagesで公開)
manifest.webmanifest, icon.svg  ホーム画面に追加したときの名前とアイコン
data/resorts.json               スキー場一覧(名前・県・緯度経度・雪マジ利用日)
data/snow.json                  積雪データ(Actionsが自動で上書き)
data/unmatched.txt              積雪データと名前が一致しなかった施設(Actionsが作る)
scripts/fetch_snow.py           積雪を集めるスクリプト
scripts/requirements.txt
.github/workflows/update-snow.yml  1日3回スクリプトを動かす設定
```

## 公開の手順(初回だけ・15分くらい)

### 1. リポジトリを作る
1. GitHubで右上の「+」→「New repository」
2. Repository name: `yukimaji-map`、**Public** を選ぶ(無料でPagesとActionsを使うため)→「Create repository」

### 2. ファイルをアップロードする
**方法A: git を使う(おすすめ。`.github` フォルダも確実に入る)**
```bash
cd yukimaji-map          # このzipを展開したフォルダ
git init -b main
git add .
git commit -m "first commit"
git remote add origin https://github.com/<ユーザー名>/yukimaji-map.git
git push -u origin main
```

**方法B: ブラウザだけで**
1. リポジトリ画面の「uploading an existing file」を開き、`.github` 以外のファイルとフォルダをドラッグして「Commit changes」
2. 「Add file」→「Create new file」でファイル名欄に `.github/workflows/update-snow.yml` と入力し、同じファイルの中身を貼り付けて「Commit changes」
   (隠しフォルダはドラッグで入らないことがあるため)

### 3. GitHub Pages をオンにする
Settings →(左メニュー)Pages → Source:「Deploy from a branch」、Branch:`main` / `/(root)` →「Save」
1〜2分後に `https://<ユーザー名>.github.io/yukimaji-map/` で開けるようになります。

### 4. Actions に書き込みを許可する
Settings → Actions → General → 一番下の Workflow permissions を **Read and write permissions** にして「Save」

### 5. 積雪データを初めて取得する
「Actions」タブ →(初回は緑のボタンでActionsを有効化)→ 左の「積雪データ更新」→「Run workflow」
緑のチェックになれば成功。以降は毎日 6:10 / 12:10 / 18:10 ごろに自動で動きます(GitHub側の混雑で数十分遅れることがあります)。

### 6. スマホで使う
1. iPhoneはSafari、AndroidはChromeで上のURLを開く
2. 右上の「📍 現在地」をタップ → 位置情報を「許可」
3. 共有メニュー →「ホーム画面に追加」でアプリのように起動できます

## うまくいかないとき

| 症状 | 確認すること |
|---|---|
| 積雪が全部「—」 | Actionsの実行ログ。`0 rows` なら取得元ページの作りが変わった可能性 → 下の「取得元を変える」 |
| 一部の施設だけ積雪が出ない | `data/unmatched.txt` を見て、`data/resorts.json` のその施設に `"aliases": ["取得元での名前"]` を追加 |
| 現在地が取れない | iPhone: 設定 → プライバシー → 位置情報サービス → Safari を「使用中のみ」に。httpsのURLで開いているかも確認 |
| Actionsが止まった | 60日間リポジトリに動きがないと定期実行が止まることがあります。Actionsタブで再度有効化 |

## 積雪の取得元について

`scripts/fetch_snow.py` の `SOURCES` に書いたページ(全国のスキー場が表で並ぶページ)から、「施設名」と「積雪」の列がある表を読み取っています。
取得元サイトの利用規約は自分でも確認してください。アクセスは1回の実行で数回、1日3回だけにしてあります。表の形が変わって読めなくなった場合、スクリプトは何も上書きしない(前回のデータを残す)ようになっています。

手元で試すとき:
```bash
pip install -r scripts/requirements.txt
python scripts/fetch_snow.py
```

## 滑走可能コース数(オープンコース数)を増やす

取得元の一覧表に載るのは「全面滑走可/一部滑走可」と全コース数までです。何コース開いているかは各スキー場の公式サイトにしかないので、よく行くスキー場だけ `fetch_snow.py` の `COURSE_SOURCES` に追加します。

1. 公式サイトの「コース・リフト運行状況」ページを開く
2. PCでそのページを右クリック →「ページのソースを表示」→ `Ctrl+F` で「滑走可」などを検索
   - **見つかる** → そのページは追加できます。URLと、開いている/閉じているコースを表す文字(例:`滑走可`、`OPEN`、`クローズ`)をメモ
   - **見つからない** → 状況をJavaScriptで後から表示しているサイトなので、この方法では取れません
3. `COURSE_SOURCES` に追加
```python
COURSE_SOURCES = {
    "苗場スキー場": {                 # resorts.json の name と同じにする
        "url": "https://…/coursemap/",
        "open": r"滑走可(?!否)",       # 開いているコース1本ごとに1回出てくる文字
        "closed": r"滑走不可|クローズ", # 閉じているコース(書けば「開/全」で表示)
    },
}
```
ページの文字の出方はサイトごとに違うので、追加したら手元で `python scripts/fetch_snow.py` を動かし、数が公式サイトと合っているか確かめてください。

## データの更新

- 雪マジの対象施設や利用日が変わったら `data/resorts.json` の `yukimaji` を直す(`A`=全日、`W`=平日のみ、`D`=曜日限定、`P`=期間限定、`U`=未発表)
- 祝日・年末年始の判定は `index.html` の `HOL` にあります(2026-27シーズン分)
- 出発地の「米泉町」の位置は `index.html` の `HOME` です
- お気に入り・メモ・交通費設定はスマホのブラウザ内にだけ保存されます(リポジトリには入りません)

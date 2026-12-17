# 雪マジMAP のルール

## 構成
- index.html 1枚の静的アプリ。GitHub Pages(main ブランチ)で公開している
- data/resorts.json:スキー場一覧(130か所)
- data/snow.json:積雪データ。GitHub Actions が自動で上書きするので手で編集しない
- scripts/fetch_snow.py:積雪の収集スクリプト(.github/workflows/update-snow.yml で1日3回実行)

## 守ること
- サーバー側の処理やビルド工程を追加しない(静的サイトのまま保つ)
- 外部ライブラリを増やすときは理由を説明して確認を取る
- スマホ(幅390px)での表示を最優先にする
- お気に入り・メモ・交通費設定はブラウザ内保存のままにする
- data/snow.json の形式を変えるときは fetch_snow.py と index.html の両方を合わせて直す
- 変更後はブラウザで 390px 表示を確認し、コンソールエラーがないか見る
- git commit / push はユーザーから指示があったときに実行する

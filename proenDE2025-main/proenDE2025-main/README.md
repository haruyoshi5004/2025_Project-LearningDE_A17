# 文教大学情報学部情報システム学科　プロジェクト演習DE 2025 A17 開発リポジトリ

横浜市向け画像認識を用いた路上不法駐輪検出システム開発プロジェクト


## ファイル構造
```
./
├──	.venv/
│	　pythonの仮想環境ディレクトリ
├──	.vscode/
│	　VScodeが使用するコンフィグ用ディレクトリ
├──	configs/
│	　コンフィグファイル類
│	├──	universal.json
│	│	　動作環境に左右されないコンフィグ
│	├──	personal.json
│	│	　開発環境ごとで変化するコンフィグ
│	└── secrets.json
│		　秘密鍵など、秘匿したい内容
├──	docs/
│	　ドキュメント、書類
├──	log/
│	　ログ
├──	src/
├──	tmp/
│	　動作中に使用されるファイルコンテンツ、または実験用ファイルの置き場
│	└── FileContent/
│		　車載映像、映像のフレーム、抜き出された自転車画像など
├──	yolo/
│	　YOLO用などのデータセットや認識モデルなどを置く
├──	.gitignore
│	　gitが無視するファイル・ディレクトリの一覧
├──	LICENCE
│	　ライセンス
├──	README.md
│	　readme
└──	requirements.txt
	　pythonが使用するモジュールの一覧
```

## 環境構築
### python
pythonは仮想環境(venv)を使います  
VSCodeにそれをやってくれる機能がある  

`Shift + Control + P`
もしくは
画面上端のウィンドウバー上の`(View)→(Command Palette)`から  
`Python: Create Environment...`から`Venv`  
pythonのバージョンは`3.12.10`  
`Select dependencies to install`と聞かれた時、requirements.txtを選択し、`OK`  
これでpythonの必要なライブラリがインストールされる  
その後、以下のコマンドで仮想環境に入る  
```ps
.venv\Scripts\activate
```
(windows cmd/PowerShell)  
```bash
source .venv/bin/activate
```
(Shell)

#### うまくいかなかった時は
##### pythonインタープリターが無い
1.12.10をインストールすること。  
+ 公式サイトからインストーラーをダウンロードしてきてインストールする際には、忘れず環境変数に追加(PATHに追加)をすること。
+ wingetなどのパッケージマネージャーを使うと楽。
##### windowsでvenvの作成でうまくいかなかった場合  
管理者権限でPowerShellターミナルを起動し、
```ps
Set-ExecutionPolicy RemoteSigned
```
コマンドを実行し、もう一度試してみる  

## サーバーの起動
```ps
python src/main.py
```
でサーバーが起動できるので、  
http://127.0.0.1:8080/  
にアクセスしてページが開ければ成功です  

終了する時はctrl+C

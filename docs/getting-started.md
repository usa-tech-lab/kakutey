# 導入ガイド (Getting Started)

本プロジェクトを開発環境でセットアップし、実行するまでの手順を説明します。

## 前提条件

- **Node.js**: v22.12.0 以上 (推奨)
- **Python**: 3.12 以上
- **uv**: Python パッケージマネージャー ([インストール方法](https://docs.astral.sh/uv/getting-started/installation/))

## セットアップ手順

### 1. リポジトリのクローン
```bash
git clone <repository-url>
cd kakutey
```

### 2. バックエンドの準備
`backend` ディレクトリへ移動し、依存関係をインストールします。

```bash
cd backend
uv sync
```
※ `uv` を使用すると、適切な Python バージョンと仮想環境が自動的に構築されます。

### 3. フロントエンドの準備
`frontend` ディレクトリへ移動し、npm パッケージをインストールします。

```bash
cd ../frontend
npm install
```

## アプリケーションの実行

開発モードで起動するには、`frontend` ディレクトリで以下のコマンドを実行します。

```bash
npm start
```

このコマンドは内部的に以下の処理を並行して実行します：
- Angular の開発サーバー起動 (`ng serve`)
- Electron プロセスの起動
- Electron からの FastAPI サーバー起動

## テストの実行

### バックエンド
```bash
cd backend
uv run pytest
```

### フロントエンド
```bash
cd frontend
npm test
```

## トラブルシューティング

### データベースのリセット
データを初期状態に戻したい場合は、`backend/kakutey.db` を削除してアプリを再起動してください。
起動時に自動的にテーブル作成と e-Tax 勘定科目のシードが実行されます。

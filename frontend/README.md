# Kakutey Frontend

Electron + Angular によるデスクトップ UI を提供します。

## セットアップ

```bash
cd frontend
npm install
```

## 開発モードで起動

```bash
npm start
```

このコマンドは以下を並行して実行します：
- Angular 開発サーバー (`ng serve`)
- Electron プロセスの起動
- Electron からの FastAPI バックエンドサーバー起動

## プロジェクト構造

| フォルダ | 説明 |
|---------|------|
| `app/`  | Electron メインプロセス (NodeJS) |
| `src/`  | Electron レンダラープロセス (Angular) |

## テスト

```bash
npm test
```

## ビルド

```bash
npm run electron:build
```

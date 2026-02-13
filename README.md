# Kakutey - 青色申告対応 帳票管理アプリ

仕訳帳への入力から青色確定申告に必要な帳票を自動生成・管理する、個人事業主向けのデスクトップアプリケーションです。

## 特徴

- **帳票の自動生成**: 仕訳を入力するだけで、現金出納帳、預金出納帳、経費帳、総勘定元帳を生成。
- **証跡管理**: 領収書や請求書（画像/PDF）を仕訳に直接添付し、タグで検索可能。
- **イミュータブルなデータ構造**: すべての変更をリビジョンとして保持し、過去の任意の時点の状態を確認・復元可能。
- **オフライン動作**: ローカルSQLiteを使用し、外部サービスに依存せず動作。

## 技術スタック

- **Frontend**: Angular 21 (TypeScript)
- **Backend**: FastAPI (Python 3.12+)
- **Desktop Shell**: Electron
- **Database**: SQLite (SQLAlchemy 2.0)

## クイックスタート

### 開発環境のセットアップ

1. **依存関係のインストール**
   ```bash
   # Frontend
   cd frontend && npm install
   
   # Backend
   cd ../backend && uv sync
   ```

2. **アプリの起動**
   ```bash
   cd frontend
   npm start
   ```

## 品質管理

会計ロジックの正確性を担保するため、実際の取引シナリオに基づいた自動検証ツールを導入しています。

- [シナリオ検証ツールの詳細 (Backend Test)](backend/README.md#シナリオ検証ツール)

## ドキュメント

詳細は `docs/` ディレクトリを参照してください。

- [導入ガイド (Getting Started)](docs/getting-started.md)
- [アーキテクチャ・設計 (Architecture)](docs/architecture.md)
- [API仕様 (API Specification)](docs/api-spec.md)
- [開発ワークフロー (Development Workflow)](docs/development-workflow.md)

## ライセンス

[MIT License](LICENSE.md)
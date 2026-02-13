from datetime import datetime
from sqlalchemy import Column, Integer, String, Date, DateTime, ForeignKey, UniqueConstraint, CheckConstraint, ForeignKeyConstraint
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

class Account(Base):
    __tablename__ = "accounts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    entity_id = Column(Integer, nullable=False)
    revision = Column(Integer, nullable=False)
    code = Column(String, nullable=False)
    name = Column(String, nullable=False)
    category = Column(String, nullable=False)
    display_order = Column(Integer, nullable=False, default=0)
    is_system = Column(Integer, nullable=False, default=0)
    standard_code = Column(String)
    report_type = Column(String)  # 'BS' or 'PL'
    report_category = Column(String)
    report_item_name = Column(String)
    parent_entity_id = Column(Integer)
    is_abstract = Column(Integer, nullable=False, default=0) # 1 if it's a summary account, 0 if it's for journals
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    deleted_at = Column(DateTime)
    __table_args__ = (
        UniqueConstraint("entity_id", "revision"),
        CheckConstraint("category IN ('asset', 'liability', 'equity', 'revenue', 'expense')"),
    )

class Company(Base):
    __tablename__ = "company"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    registration_number = Column(String)
    fiscal_year_start_month = Column(Integer, nullable=False, default=1)
    updated_at = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now)
    __table_args__ = (
        CheckConstraint("id = 1"),
        CheckConstraint("fiscal_year_start_month BETWEEN 1 AND 12"),
    )

class Journal(Base):
    __tablename__ = "journals"
    id = Column(Integer, primary_key=True, autoincrement=True)
    entity_id = Column(Integer, nullable=False)
    revision = Column(Integer, nullable=False)
    journal_date = Column(Date, nullable=False)
    description = Column(String)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    deleted_at = Column(DateTime)
    __table_args__ = (
        UniqueConstraint("entity_id", "revision"),
    )
    lines = relationship("JournalLine", back_populates="journal")

class JournalLine(Base):
    __tablename__ = "journal_lines"
    id = Column(Integer, primary_key=True, autoincrement=True)
    journal_entity_id = Column(Integer, nullable=False)
    journal_revision = Column(Integer, nullable=False)
    side = Column(String, nullable=False)
    account_id = Column(Integer, nullable=False)
    amount = Column(Integer, nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(["journal_entity_id", "journal_revision"], ["journals.entity_id", "journals.revision"]),
        CheckConstraint("side IN ('debit', 'credit')"),
    )
    journal = relationship("Journal", primaryjoin="and_(JournalLine.journal_entity_id==Journal.entity_id, JournalLine.journal_revision==Journal.revision)", back_populates="lines")

class Evidence(Base):
    __tablename__ = "evidences"
    id = Column(Integer, primary_key=True, autoincrement=True)
    entity_id = Column(Integer, nullable=False)
    revision = Column(Integer, nullable=False)
    file_id = Column(String, nullable=False) # UUID
    display_name = Column(String, nullable=False)
    file_type = Column(String, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    deleted_at = Column(DateTime)
    __table_args__ = (
        UniqueConstraint("entity_id", "revision"),
    )

class EvidenceTag(Base):
    __tablename__ = "evidence_tags"
    id = Column(Integer, primary_key=True, autoincrement=True)
    evidence_entity_id = Column(Integer, nullable=False)
    evidence_revision = Column(Integer, nullable=False)
    tag_name = Column(String, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    deleted_at = Column(DateTime)

class JournalEvidenceLink(Base):
    __tablename__ = "journal_evidence_links"
    id = Column(Integer, primary_key=True, autoincrement=True)
    journal_entity_id = Column(Integer, nullable=False)
    journal_revision = Column(Integer, nullable=False)
    evidence_entity_id = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    deleted_at = Column(DateTime)

class FixedAsset(Base):
    __tablename__ = "fixed_assets"
    id = Column(Integer, primary_key=True, autoincrement=True)
    entity_id = Column(Integer, nullable=False)
    revision = Column(Integer, nullable=False)
    name = Column(String, nullable=False)
    acquisition_date = Column(Date, nullable=False)
    acquisition_cost = Column(Integer, nullable=False)
    useful_life = Column(Integer, nullable=False)
    depreciation_method = Column(String, nullable=False)
    purchase_journal_entity_id = Column(Integer) # Linked journal
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    deleted_at = Column(DateTime)
    __table_args__ = (
        UniqueConstraint("entity_id", "revision"),
        CheckConstraint("depreciation_method IN ('straight_line', 'declining_balance')"),
    )

class ClosingStatus(Base):
    __tablename__ = "closing_statuses"
    year = Column(Integer, primary_key=True)
    status = Column(String, nullable=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.now)
    __table_args__ = (
        CheckConstraint("status IN ('open', 'closed')"),
    )

class OpeningBalance(Base):
    __tablename__ = "opening_balances"
    id = Column(Integer, primary_key=True, autoincrement=True)
    year = Column(Integer, nullable=False)
    account_id = Column(Integer, nullable=False)
    balance = Column(Integer, nullable=False)
    __table_args__ = (
        UniqueConstraint("year", "account_id"),
    )

class Draft(Base):
    __tablename__ = "drafts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String, nullable=False)
    description = Column(String)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(DateTime, nullable=False, default=datetime.now, onupdate=datetime.now)
    entries = relationship("DraftEntry", back_populates="draft", cascade="all, delete-orphan")

class DraftEntry(Base):
    __tablename__ = "draft_entries"
    id = Column(Integer, primary_key=True, autoincrement=True)
    draft_id = Column(Integer, ForeignKey("drafts.id", ondelete="CASCADE"), nullable=False)
    journal_date = Column(Date, nullable=False)
    description = Column(String)
    sort_order = Column(Integer, nullable=False, default=0)
    draft = relationship("Draft", back_populates="entries")
    lines = relationship("DraftEntryLine", back_populates="entry", cascade="all, delete-orphan")
    evidence_links = relationship("DraftEntryEvidenceLink", back_populates="entry", cascade="all, delete-orphan")

class DraftEntryLine(Base):
    __tablename__ = "draft_entry_lines"
    id = Column(Integer, primary_key=True, autoincrement=True)
    draft_entry_id = Column(Integer, ForeignKey("draft_entries.id", ondelete="CASCADE"), nullable=False)
    side = Column(String, nullable=False)
    account_id = Column(Integer, nullable=False)
    amount = Column(Integer, nullable=False)
    __table_args__ = (
        CheckConstraint("side IN ('debit', 'credit')"),
    )
    entry = relationship("DraftEntry", back_populates="lines")

class FixedAssetDepreciationLink(Base):
    __tablename__ = "fixed_asset_depreciation_links"
    id = Column(Integer, primary_key=True, autoincrement=True)
    fixed_asset_entity_id = Column(Integer, nullable=False)
    journal_entity_id = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    deleted_at = Column(DateTime)

class DraftEntryEvidenceLink(Base):
    __tablename__ = "draft_entry_evidence_links"
    id = Column(Integer, primary_key=True, autoincrement=True)
    draft_entry_id = Column(Integer, ForeignKey("draft_entries.id", ondelete="CASCADE"), nullable=False)
    evidence_entity_id = Column(Integer, nullable=False)
    entry = relationship("DraftEntry", back_populates="evidence_links")
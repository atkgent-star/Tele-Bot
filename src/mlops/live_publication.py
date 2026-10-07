# -*- coding: utf-8 -*-
"""
src/mlops/live_publication.py — AC-07 Atomic Publication Repository
===================================================================
Đóng gói toàn bộ logic cam kết phát hành tín hiệu, quản lý phiên bản và
đóng băng ngày tín hiệu theo quy chuẩn giao dịch nguyên tử (Atomic Publication Closure).
"""

import hashlib
import json
import logging
import uuid
from datetime import datetime
from typing import List, Dict, Any, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session
from src.data.database import (
    SessionLocal,
    LiveSignalCommit,
    LiveStreamRevision,
    SignalDayFreeze,
    TelegramDeliveryOutbox,
    ModelSignal,
)

logger = logging.getLogger("LivePublicationRepository")


class PublicationFreezeConflictError(Exception):
    """Ngoại lệ khi cố gắng commit đè lên một ngày tín hiệu đã bị đóng băng (Day Frozen)."""
    pass


class PublicationIntegrityError(Exception):
    """Ngoại lệ khi vi phạm tính toàn vẹn của giao dịch phát hành tín hiệu."""
    pass


class LivePublicationRepository:
    """
    Kho lưu trữ và điều phối phát hành tín hiệu nguyên tử (Single Source of Publication Truth).
    """

    def __init__(self, session_factory=None):
        if session_factory is not None:
            self.session_factory = session_factory
        else:
            import src.data.database as _db_mod
            self.session_factory = getattr(_db_mod, "SessionLocal", SessionLocal)

    def _get_session(self, session: Optional[Session] = None) -> Session:
        s = session if session is not None else self.session_factory()
        try:
            s.execute(text("PRAGMA synchronous=FULL"))
        except Exception:
            pass
        return s

    def is_day_frozen(self, stream: str, date: str, session: Optional[Session] = None) -> bool:
        """Kiểm tra xem luồng `stream` vào ngày `date` đã bị khóa cứng (frozen) hay chưa."""
        s = self._get_session(session)
        close_on_exit = session is None
        try:
            # 1. Kiểm tra bảng SignalDayFreeze cho luồng cụ thể hoặc luồng chung 'all'
            frozen = s.query(SignalDayFreeze).filter(
                SignalDayFreeze.date == date,
                SignalDayFreeze.stream.in_([stream, "all"])
            ).first()
            if frozen is not None:
                return True
            # 2. Legacy guard: Nếu bất kỳ ModelSignal nào của luồng đã có telegram_sent_at != None
            sig_query = s.query(ModelSignal).filter(
                ModelSignal.date == date,
                ModelSignal.telegram_sent_at.isnot(None)
            )
            if stream != "all":
                sig_query = sig_query.filter(ModelSignal.model_name == stream)
            return sig_query.first() is not None
        finally:
            if close_on_exit:
                s.close()

    def get_day_freeze(self, stream: str, date: str, session: Optional[Session] = None) -> Optional[SignalDayFreeze]:
        """Lấy bản ghi đóng băng ngày nếu có."""
        s = self._get_session(session)
        close_on_exit = session is None
        try:
            rec = s.query(SignalDayFreeze).filter_by(stream=stream, date=date).first()
            if not rec and stream != "all":
                rec = s.query(SignalDayFreeze).filter_by(stream="all", date=date).first()
            if rec and close_on_exit:
                s.expunge(rec)
            return rec
        finally:
            if close_on_exit:
                s.close()

    def freeze_stream_day(
        self,
        stream: str,
        date: str,
        commit_id: str,
        payload_snapshot: Any,
        frozen_by: str = "TELEGRAM_OUTBOX",
        session: Optional[Session] = None,
    ) -> SignalDayFreeze:
        """
        Đóng băng bất biến một luồng theo ngày trước khi phát tán ra bên ngoài.
        """
        s = self._get_session(session)
        close_on_exit = session is None
        try:
            existing = s.query(SignalDayFreeze).filter_by(stream=stream, date=date).first()
            if existing:
                if close_on_exit:
                    s.expunge(existing)
                return existing

            snapshot_str = (
                json.dumps(payload_snapshot, ensure_ascii=False, sort_keys=True)
                if not isinstance(payload_snapshot, str)
                else payload_snapshot
            )
            snap_hash = hashlib.sha256(snapshot_str.encode("utf-8")).hexdigest()

            freeze_rec = SignalDayFreeze(
                stream=stream,
                date=date,
                region="MB",
                commit_id=commit_id,
                payload_snapshot=snapshot_str,
                snapshot_hash=snap_hash,
                frozen_by=frozen_by,
                frozen_at=datetime.utcnow(),
            )
            s.add(freeze_rec)
            s.commit()
            s.refresh(freeze_rec)
            if close_on_exit:
                s.expunge(freeze_rec)
            logger.info(f"❄️ [DAY-FREEZE] Đã đóng băng stream '{stream}' ngày {date} (Commit: {commit_id}) bởi {frozen_by}")
            return freeze_rec
        except Exception as e:
            s.rollback()
            raise PublicationIntegrityError(f"Không thể freeze stream day {stream}/{date}: {e}") from e
        finally:
            if close_on_exit:
                s.close()

    def freeze_day_and_enqueue(
        self,
        streams: List[str],
        date: str,
        commit_id: str,
        payload_snapshot: Any,
        outbox_payload: Any,
        region: str = "MB",
        frozen_by: str = "TELEGRAM_OUTBOX",
        session: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """
        AC-07 (P0 Fix): Thực hiện Đóng băng ngày (Day Freeze) và Ghi nhận Outbox trong CÙNG MỘT transaction.
        Đảm bảo không xảy ra phân mảnh: không bao giờ freeze mà thiếu outbox, hoặc outbox mà thiếu freeze.
        Nếu thất bại, rollback toàn bộ và raise PublicationIntegrityError (Fail-Closed).
        """
        s = self._get_session(session)
        close_on_exit = session is None
        try:
            try:
                s.execute(text("BEGIN IMMEDIATE"))
            except Exception:
                pass

            snapshot_str = (
                json.dumps(payload_snapshot, ensure_ascii=False, sort_keys=True)
                if not isinstance(payload_snapshot, str)
                else payload_snapshot
            )
            snap_hash = hashlib.sha256(snapshot_str.encode("utf-8")).hexdigest()
            now = datetime.utcnow()

            all_streams = set(streams)
            all_streams.add("all")

            frozen_records = []
            for st in all_streams:
                existing = s.query(SignalDayFreeze).filter_by(stream=st, date=date).first()
                if existing:
                    if existing.snapshot_hash and existing.snapshot_hash != snap_hash:
                        raise PublicationFreezeConflictError(
                            f"Stream '{st}' ngày {date} đã bị freeze với snapshot khác ({existing.snapshot_hash} != {snap_hash})!"
                        )
                    frozen_records.append(existing)
                else:
                    frz = SignalDayFreeze(
                        stream=st,
                        date=date,
                        region=region,
                        commit_id=commit_id,
                        payload_snapshot=snapshot_str,
                        snapshot_hash=snap_hash,
                        frozen_by=frozen_by,
                        frozen_at=now,
                    )
                    s.add(frz)
                    frozen_records.append(frz)

            outbox_id = f"out_{date}_{uuid.uuid4().hex[:8]}"
            outbox_str = (
                json.dumps(outbox_payload, ensure_ascii=False, sort_keys=True)
                if not isinstance(outbox_payload, str)
                else outbox_payload
            )

            out_rec = TelegramDeliveryOutbox(
                outbox_id=outbox_id,
                created_at=now,
                date=date,
                region=region,
                stream="daily_report",
                commit_id=commit_id,
                payload_json=outbox_str,
                snapshot_hash=snap_hash,
                status="ENQUEUED",
                attempts=0,
            )
            s.add(out_rec)

            s.commit()
            logger.info(
                f"❄️📦 [FREEZE-AND-ENQUEUE] Thành công cho {len(all_streams)} streams ngày {date}. "
                f"Outbox ID: {outbox_id}, Snapshot Hash: {snap_hash[:10]}..."
            )
            return {
                "status": "FROZEN_AND_ENQUEUED",
                "outbox_id": outbox_id,
                "snapshot_hash": snap_hash,
                "streams_frozen": list(all_streams),
                "commit_id": commit_id,
            }
        except Exception as e:
            s.rollback()
            logger.error(f"❌ [FREEZE-AND-ENQUEUE-FAILED] Lỗi khi freeze & enqueue {date}: {e}")
            raise PublicationIntegrityError(f"Giao dịch Freeze & Enqueue thất bại: {e}") from e
        finally:
            if close_on_exit:
                s.close()

    def get_active_stream_revision(
        self, stream: str, date: str, session: Optional[Session] = None
    ) -> Optional[LiveStreamRevision]:
        """Truy xuất phiên bản active duy nhất hiện hành của stream."""
        s = self._get_session(session)
        close_on_exit = session is None
        try:
            rev = s.query(LiveStreamRevision).filter_by(stream=stream, date=date).first()
            if rev and close_on_exit:
                s.expunge(rev)
            return rev
        finally:
            if close_on_exit:
                s.close()

    def commit_atomic_publication(
        self,
        stream: str,
        date: str,
        model_id: str,
        bundle_hash: str,
        signal_rows: List[Dict[str, Any]],
        source_operation_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        idempotency_key: Optional[str] = None,
        expected_revision: Optional[int] = None,
        region: str = "MB",
        session: Optional[Session] = None,
    ) -> Dict[str, Any]:
        """
        Thực hiện chuỗi cam kết phát hành nguyên tử (Atomic Publication Closure):
        1. Kiểm tra Day Freeze: Nếu đã freeze -> REJECT (Fail-closed).
        2. Idempotency Check:
           - Cùng key & cùng payload & đang active -> ALREADY_COMMITTED (idempotent, không tạo commit mới).
           - Cùng key nhưng khác payload_hash -> raise IDEMPOTENCY_PAYLOAD_CONFLICT.
           - Cùng key nhưng revision hiện hành > revision của commit cũ -> SUPERSEDED (A -> B -> retry A giữ B).
        3. CAS Expected Revision Check: Kiểm tra revision hiện hành có khớp expected_revision hay không.
        4. Ghi LiveSignalCommit, cập nhật LiveStreamRevision (seq += 1), upsert table_model_signals.
        5. Tất cả commit trong 1 transaction duy nhất (Atomic Closure).
        """
        s = self._get_session(session)
        close_on_exit = session is None
        try:
            # SQLite IMMEDIATE transaction lock
            try:
                s.execute(text("BEGIN IMMEDIATE"))
            except Exception:
                pass

            # Chuẩn hóa payload_hash và idempotency_key
            canonical_rows_json = json.dumps(signal_rows, sort_keys=True, ensure_ascii=False)
            payload_hash = hashlib.sha256(canonical_rows_json.encode("utf-8")).hexdigest()
            if not idempotency_key:
                idempotency_key = f"{region}_{stream}_{model_id}_{bundle_hash}_{date}"

            # 1. Day Freeze Check
            if self.is_day_frozen(stream, date, session=s):
                allow_locked = (metadata or {}).get("allow_locked_day", False)
                if not allow_locked:
                    raise PublicationFreezeConflictError(
                        f"Stream '{stream}' ngày {date} đã bị đóng băng bất biến! "
                        f"Cấm tuyệt đối mọi thao tác commit đè."
                    )
                # Trường hợp Verified Locked Day (I10 / T25): model verified dùng cho ngày sau, không ghi signal ngày khóa
                return {
                    "commit_id": f"cmt_locked_{stream}_{date}",
                    "stream": stream,
                    "date": date,
                    "revision_seq": 0,
                    "rows_count": 0,
                    "db_committed": False,
                    "status": "VERIFIED_LOCKED_DAY",
                    "outcome": "VERIFIED_LOCKED_DAY",
                    "active": False,
                }

            cur_rev = s.query(LiveStreamRevision).filter_by(stream=stream, date=date).first()
            cur_seq = cur_rev.revision_seq if cur_rev else 0

            # 2. Idempotency & Replay Verification
            existing = s.query(LiveSignalCommit).filter_by(idempotency_key=idempotency_key).first()
            if existing:
                # 2.1 Kiểm tra xung đột payload hash
                if existing.payload_hash and existing.payload_hash != payload_hash:
                    raise PublicationIntegrityError(
                        f"IDEMPOTENCY_PAYLOAD_CONFLICT: Commit đã tồn tại với payload_hash {existing.payload_hash} "
                        f"khác với hash mới {payload_hash} cho key '{idempotency_key}'."
                    )

                # 2.2 Kiểm tra nếu commit này đang là active
                if cur_rev and cur_rev.active_commit_id == existing.commit_id:
                    logger.info(f"⏭️ [IDEMPOTENT-REPLAY] Commit {existing.commit_id} đã active cho {stream}/{date}.")
                    return {
                        "commit_id": existing.commit_id,
                        "stream": stream,
                        "date": date,
                        "revision_seq": cur_rev.revision_seq,
                        "rows_count": existing.signal_rows_count,
                        "db_committed": True,
                        "status": "ALREADY_COMMITTED",
                        "outcome": "IDEMPOTENT_REPLAY",
                        "active": True,
                    }

                # 2.3 Trường hợp A -> B -> retry A:
                # Nếu cur_rev đang trỏ tới một commit khác (ví dụ B) hoặc revision cao hơn,
                # retry A đã bị SUPERSEDED. TUYỆT ĐỐI KHÔNG cập nhật revision hay ModelSignal!
                if cur_rev and (cur_rev.revision_seq > existing.publication_revision or cur_rev.active_commit_id != existing.commit_id):
                    logger.warning(
                        f"⚠️ [SUPERSEDED-REPLAY] Retry A ({existing.commit_id}, rev={existing.publication_revision}) "
                        f"đã bị thay thế bởi active commit ({cur_rev.active_commit_id}, rev={cur_rev.revision_seq}). "
                        f"Giữ nguyên trạng thái hiện tại (B)."
                    )
                    return {
                        "commit_id": existing.commit_id,
                        "stream": stream,
                        "date": date,
                        "revision_seq": cur_rev.revision_seq,
                        "active_commit_id": cur_rev.active_commit_id,
                        "rows_count": 0,
                        "db_committed": True,
                        "status": "SUPERSEDED",
                        "outcome": "SUPERSEDED_REPLAY",
                        "active": False,
                    }

            # 3. Expected Revision Check (CAS Guard)
            if expected_revision is not None and cur_seq != expected_revision:
                raise PublicationIntegrityError(
                    f"REVISION_CONFLICT: Expected revision {expected_revision} nhưng revision hiện tại là {cur_seq}."
                )

            # 4. Sinh commit mới
            commit_id = f"cmt_{stream}_{date}_{uuid.uuid4().hex[:10]}"
            now = datetime.utcnow()
            next_seq = cur_seq + 1

            commit_rec = LiveSignalCommit(
                commit_id=commit_id,
                idempotency_key=idempotency_key,
                created_at=now,
                published_date=date,
                region=region,
                stream=stream,
                model_id=model_id,
                bundle_hash=bundle_hash,
                source_operation_id=source_operation_id,
                payload_hash=payload_hash,
                previous_revision=cur_seq,
                publication_revision=next_seq,
                signal_rows_count=len(signal_rows),
                status="COMMITTED",
                outcome="COMMITTED",
                canonical_rows_json=canonical_rows_json,
                metadata_json=json.dumps(metadata or {}, ensure_ascii=False),
            )
            s.add(commit_rec)

            # Đánh dấu các commit cũ cùng ngày/stream là SUPERSEDED
            old_commits = (
                s.query(LiveSignalCommit)
                .filter(
                    LiveSignalCommit.stream == stream,
                    LiveSignalCommit.published_date == date,
                    LiveSignalCommit.commit_id != commit_id,
                    LiveSignalCommit.status == "COMMITTED",
                )
                .all()
            )
            for oc in old_commits:
                oc.status = "SUPERSEDED"

            # 5. Upsert LiveStreamRevision
            if cur_rev:
                cur_rev.active_commit_id = commit_id
                cur_rev.model_id = model_id
                cur_rev.bundle_hash = bundle_hash
                cur_rev.revision_seq = next_seq
                cur_rev.region = region
                cur_rev.updated_at = now
            else:
                cur_rev = LiveStreamRevision(
                    stream=stream,
                    date=date,
                    region=region,
                    active_commit_id=commit_id,
                    model_id=model_id,
                    bundle_hash=bundle_hash,
                    revision_seq=1,
                    updated_at=now,
                )
                s.add(cur_rev)

            # 6. Upsert vào table_model_signals
            from src.pipeline.db_persistence import write_signal_rows
            write_signal_rows(s, signal_rows, publication_context={"commit_id": commit_id, "stream": stream})

            s.commit()
            logger.info(
                f"✅ [ATOMIC-COMMIT-SUCCESS] {stream} ngày {date}: Commit={commit_id}, "
                f"RevSeq={next_seq}, Rows={len(signal_rows)}, IdempKey={idempotency_key}"
            )

            return {
                "commit_id": commit_id,
                "stream": stream,
                "date": date,
                "revision_seq": next_seq,
                "rows_count": len(signal_rows),
                "db_committed": True,
                "status": "SIGNALS_COMMITTED",
                "outcome": "COMMITTED",
                "active": True,
            }

        except Exception as e:
            s.rollback()
            logger.error(f"❌ [ATOMIC-COMMIT-FAILED] {stream} ngày {date}: {e}")
            raise
        finally:
            if close_on_exit:
                s.close()

    def enqueue_telegram_outbox(
        self,
        stream: str,
        date: str,
        commit_id: str,
        payload: Any,
        session: Optional[Session] = None,
    ) -> TelegramDeliveryOutbox:
        """Ghi nhận thông điệp vào hàng đợi Outbox trước khi gửi (Freeze-Before-Send)."""
        s = self._get_session(session)
        close_on_exit = session is None
        try:
            outbox_id = f"out_{stream}_{date}_{uuid.uuid4().hex[:8]}"
            payload_str = json.dumps(payload, ensure_ascii=False) if not isinstance(payload, str) else payload

            out_rec = TelegramDeliveryOutbox(
                outbox_id=outbox_id,
                created_at=datetime.utcnow(),
                date=date,
                stream=stream,
                commit_id=commit_id,
                payload_json=payload_str,
                status="ENQUEUED",
                attempts=0,
            )
            s.add(out_rec)
            s.commit()
            s.refresh(out_rec)
            if close_on_exit:
                s.expunge(out_rec)
            return out_rec
        except Exception as e:
            s.rollback()
            raise PublicationIntegrityError(f"Không thể enqueue outbox cho {stream}/{date}: {e}") from e
        finally:
            if close_on_exit:
                s.close()

    def fetch_pending_outbox(
        self, limit: int = 10, session: Optional[Session] = None
    ) -> List[TelegramDeliveryOutbox]:
        """Lấy danh sách các bản tin đang chờ gửi trong Outbox."""
        s = self._get_session(session)
        close_on_exit = session is None
        try:
            items = (
                s.query(TelegramDeliveryOutbox)
                .filter(
                    TelegramDeliveryOutbox.status.in_(["ENQUEUED", "FAILED"]),
                    TelegramDeliveryOutbox.attempts < 3,
                )
                .order_by(TelegramDeliveryOutbox.created_at.asc())
                .limit(limit)
                .all()
            )
            if close_on_exit:
                for it in items:
                    s.expunge(it)
            return items
        finally:
            if close_on_exit:
                s.close()

    def mark_outbox_sending(self, outbox_id: str, session: Optional[Session] = None) -> bool:
        """Đánh dấu bản tin đang trong trạng thái gửi (SENDING)."""
        s = self._get_session(session)
        close_on_exit = session is None
        try:
            rec = s.query(TelegramDeliveryOutbox).filter_by(outbox_id=outbox_id).first()
            if rec:
                rec.status = "SENDING"
                rec.attempts += 1
                s.commit()
                return True
            return False
        except Exception:
            s.rollback()
            return False
        finally:
            if close_on_exit:
                s.close()

    def mark_outbox_sent(self, outbox_id: str, session: Optional[Session] = None) -> bool:
        """Đánh dấu bản tin đã gửi thành công."""
        s = self._get_session(session)
        close_on_exit = session is None
        try:
            rec = s.query(TelegramDeliveryOutbox).filter_by(outbox_id=outbox_id).first()
            if rec:
                rec.status = "SENT"
                rec.sent_at = datetime.utcnow()
                s.commit()
                return True
            return False
        except Exception:
            s.rollback()
            return False
        finally:
            if close_on_exit:
                s.close()

    def mark_outbox_failed(self, outbox_id: str, error_message: str, force_failed: bool = False, session: Optional[Session] = None) -> bool:
        """Đánh dấu lần gửi thất bại và ghi nhận lỗi."""
        s = self._get_session(session)
        close_on_exit = session is None
        try:
            rec = s.query(TelegramDeliveryOutbox).filter_by(outbox_id=outbox_id).first()
            if rec:
                rec.attempts += 1
                rec.error_message = str(error_message)
                rec.status = "FAILED" if (force_failed or rec.attempts >= 3) else "ENQUEUED"
                s.commit()
                return True
            return False
        except Exception:
            s.rollback()
            return False
        finally:
            if close_on_exit:
                s.close()

"""Выполнение оплаченного разбора по шагам. Шаг пишется в БД до работы, экран его видит."""

import logging
import uuid
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import UTC, datetime

from app.application.razbor.ports import Repository
from app.domain.orders.entities import Order
from app.domain.razbor.entities import (
    COLORS_DONE,
    COLORS_FAILED,
    COLORS_QUEUED,
    COLORS_RUNNING,
    DRAW_SOURCE,
    MAKEUP_MAP,
    PDF_CACHE,
    PORTRAIT,
    STEP_ANALYSIS,
    STEP_CHECK,
    STEP_DONE,
    STEP_DRAW,
    OrderReport,
    pdf_cache_name,
)

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class DrawJob:
    """Одна картинка: id варианта (стрижка или оттенок) и текст запроса к модели рисования."""

    key: str
    prompt: str
    # Перекраска: рисуем не с исходного фото, а поверх готовой картинки base дешёвой моделью.
    # Если она не справилась, fallback рисуется основной моделью с исходного фото.
    base: str | None = None
    fallback: str | None = None


@dataclass(frozen=True)
class Analysis:
    report: dict[str, object]
    jobs: list[DrawJob]
    cost_kopecks: int = 0


@dataclass(frozen=True)
class Drawn:
    data: bytes
    cost_kopecks: int = 0


@dataclass
class Deps:
    load_photo: Callable[[str], bytes]
    # Причина отказа по качеству фото или None.
    check_photo: Callable[[bytes], str | None]
    analyze: Callable[[bytes], Analysis]
    draw: Callable[[bytes, str], Drawn]
    save_image: Callable[[str, bytes], None]
    max_parallel: int = 4
    # Дешёвая модель для перекрасок; без неё перекраски рисуются основной моделью.
    recolor: Callable[[bytes, str], Drawn] | None = None
    notify: Callable[[Order], None] | None = None
    # Письмо с обновлённым PDF, когда готов купленный набор оттенков.
    notify_colors: Callable[[Order], None] | None = None
    cleanup_sources: Callable[[Order], None] | None = None
    # Уменьшенная копия лица для PDF; без неё кладём исходные байты.
    make_portrait: Callable[[bytes], bytes] | None = None
    # Кадр для нейронки картинок: голова-плечи на ровном фоне; без него шлём исходник.
    prepare_for_draw: Callable[[bytes], Drawn] | None = None
    # Похожесть лица на картинке к исходнику (косинус), None если лицо не нашли.
    likeness: Callable[[bytes, bytes], float | None] | None = None
    # Текстовый JSON-разбор пожелания; без него только словарь с опечатками.
    wish_complete: Callable[[str], tuple[dict[str, object] | None, int]] | None = None
    # Перегенерация образа: по отчёту и ключу образа новый образ (другая стрижка не длиннее
    # нынешних волос и другой оттенок) и запрос к нейронке; плюс удаление старого файла.
    # Без них перегенерация не работает, основной разбор от них не зависит.
    regen_look: Callable[[dict[str, object], str], tuple[dict[str, object], str] | None] | None = (
        None
    )
    # Доплата «в других цветах»: по образу запрос дешёвой перекраски и запасной полной отрисовки.
    colors_prompts: Callable[[dict[str, object]], tuple[str, str]] | None = None
    delete_image: Callable[[str], None] | None = None
    # Карта макияжа на лучшем образе: (отчёт, картинка образа) → JPEG или None (лицо не нашли).
    makeup_map: Callable[[dict[str, object], bytes], bytes | None] | None = None


def _draw_once_more(deps: Deps, photo: bytes, job: DrawJob) -> Drawn:
    """Одна картинка из шестнадцати не должна ронять весь разбор: при сбое рисуем ещё раз."""
    try:
        return deps.draw(photo, job.prompt)
    except Exception:
        log.warning("razbor draw retry variant=%s", job.key, exc_info=True)
        return deps.draw(photo, job.prompt)


# Ниже этого картинку молча перерисовываем один раз. Та же женщина даёт 0.84-0.88, чужая 0.3.
LIKENESS_MIN = 0.5


def _alike(deps: Deps, photo: bytes, job: DrawJob, draw: Callable[[], Drawn]) -> Drawn:
    """Непохожую картинку рисуем ещё раз и оставляем ту, где человек больше похож на себя."""
    first = draw()
    if deps.likeness is None:
        return first
    try:
        score = deps.likeness(photo, first.data)
    except Exception:
        log.warning("razbor likeness failed variant=%s", job.key, exc_info=True)
        return first
    if score is None or score >= LIKENESS_MIN:
        return first
    log.warning("razbor unlike variant=%s score=%.2f, redrawing", job.key, score)
    try:
        second = draw()
        score2 = deps.likeness(photo, second.data)
    except Exception:
        log.warning("razbor redraw failed variant=%s", job.key, exc_info=True)
        return first
    best = second if score2 is not None and score2 > score else first
    return Drawn(data=best.data, cost_kopecks=first.cost_kopecks + second.cost_kopecks)


def _draw_checked(deps: Deps, photo: bytes, job: DrawJob) -> Drawn:
    return _alike(deps, photo, job, lambda: _draw_once_more(deps, photo, job))


def _recolor_checked(deps: Deps, photo: bytes, base: bytes, job: DrawJob) -> Drawn:
    return _alike(deps, photo, job, lambda: _recolor(deps, photo, base, job))


def _recolor(deps: Deps, photo: bytes, base: bytes, job: DrawJob) -> Drawn:
    """Перекраска готовой стрижки дешёвой моделью, при сбое основная модель с исходного фото."""
    if deps.recolor is not None:
        try:
            return deps.recolor(base, job.prompt)
        except Exception:
            log.warning("razbor recolor failed variant=%s", job.key, exc_info=True)
    full = DrawJob(job.key, job.fallback or job.prompt)
    return _draw_once_more(deps, photo, full)


def image_key(order_id: uuid.UUID, variant: str) -> str:
    return f"orders/{order_id}/razbor/{variant}.jpg"


def _now() -> datetime:
    return datetime.now(UTC)


def _fail(session: Repository, deps: Deps, r: OrderReport, order: Order, error: str) -> None:
    """Окончательный сбой. Решение о возврате принимает человек."""
    log.warning("razbor failed order=%s error=%s", order.id, error)
    r.status = "failed"
    r.error = error[:300]
    r.finished_at = _now()
    order.status = "failed"
    session.commit()
    from app.infrastructure.alerts import client_email, safe_alert

    if error.startswith("attempts_exhausted"):
        safe_alert(
            f"🛑 Разбор остановлен, повторы исчерпаны: {MAX_ATTEMPTS} запуска подряд прервались\n"
            f"Заказ {order.id}\nКлиент: {client_email(order.user_id)}\n"
            "Автоматических повторов больше не будет, чтобы не платить за генерацию по кругу. "
            "Проверь память worker-razbor, потом реши: повтор вручную или возврат.\n"
            f"Код: {error[:300]}",
            wait=True,
        )
    else:
        safe_alert(
            f"❌ Разбор упал после оплаты, нужен возврат или повтор\nЗаказ {order.id}\n"
            f"Клиент: {client_email(order.user_id)}\nКод: {error[:300]}",
            wait=True,
        )
    # Исходное фото убираем и при неудаче: иначе оно ждёт фоновую уборку.
    _cleanup(deps, order)


def _step(session: Repository, r: OrderReport, step: str) -> None:
    r.step = step
    session.commit()


def _with_wishes(
    analysis: Analysis,
    order: Order,
    complete: Callable[[str], tuple[dict[str, object] | None, int]] | None = None,
) -> Analysis:
    """Подменяет 1–2 образа по тексту поля wish, если клиент его заполнил."""
    from app.infrastructure.razbor import studio
    from app.infrastructure.razbor.wishes import apply_wishes, resolve_wishes, wish_text

    raw = analysis.report.get("looks")
    text = wish_text(order.inputs, order.recipe_snapshot)
    if not isinstance(raw, list) or not text.strip():
        return analysis
    looks = [lk for lk in raw if isinstance(lk, dict)]
    color = analysis.report.get("color_type")
    ctype_id = color.get("id") if isinstance(color, dict) else None
    level = analysis.report.get("hair_level")
    wishes, extra = resolve_wishes(
        text,
        color_type_id=str(ctype_id) if ctype_id else None,
        hair_level=level if isinstance(level, int) else None,
        complete=complete,
    )
    updated = apply_wishes(
        looks,
        text,
        color_type_id=str(ctype_id) if ctype_id else None,
        hair_level=level if isinstance(level, int) else None,
        wishes=wishes,
    )
    cost = analysis.cost_kopecks + extra
    if updated == looks:
        if extra == 0:
            return analysis
        return Analysis(report=analysis.report, jobs=analysis.jobs, cost_kopecks=cost)
    report = dict(analysis.report)
    report["looks"] = updated
    jobs = [DrawJob(str(lk["key"]), studio.prompt(lk)) for lk in updated if lk.get("key")]
    return Analysis(report=report, jobs=jobs, cost_kopecks=cost)


# Сколько раз разбор может запускаться, считая первый. Дальше сбой и алерт, без платного цикла.
MAX_ATTEMPTS = 3


def _saved_analysis(r: OrderReport) -> Analysis | None:
    """Сохранённый анализ прошлого запуска, если воркер упал уже на рисовании."""
    if r.step != STEP_DRAW or not isinstance(r.report, dict):
        return None
    looks = r.report.get("looks")
    if not isinstance(looks, list) or not looks:
        return None
    from app.infrastructure.razbor import studio

    try:
        jobs = [
            DrawJob(str(lk["key"]), studio.prompt(lk))
            for lk in looks
            if isinstance(lk, dict) and lk.get("key")
        ]
    except Exception:
        log.warning("razbor resume: cannot rebuild jobs", exc_info=True)
        return None
    if not jobs:
        return None
    return Analysis(report=dict(r.report), jobs=jobs, cost_kopecks=0)


def _draw_source(deps: Deps, order: Order, data: bytes, resumed: bool) -> bytes:
    """Кадр голова-плечи для нейронки. При продолжении берём сохранённый, не считаем заново."""
    if resumed:
        try:
            return deps.load_photo(image_key(order.id, DRAW_SOURCE))
        except Exception:
            log.warning("razbor resume: draw source missing order=%s", order.id)
    src = data
    if deps.prepare_for_draw is not None:
        try:
            src = deps.prepare_for_draw(data).data
        except Exception:
            log.warning(
                "razbor framing failed order=%s, drawing from original", order.id, exc_info=True
            )
    try:
        # Кадр храним для кнопки «Перегенерировать образ» и для продолжения после падения.
        deps.save_image(image_key(order.id, DRAW_SOURCE), src)
    except Exception:
        log.warning("razbor draw source save failed order=%s", order.id, exc_info=True)
    return src


def process_report(session: Repository, deps: Deps, report_id: uuid.UUID) -> None:
    """Один разбор от проверки фото до готовых картинок. Платный вызов не повторяется."""
    if session.claim_report(report_id) is None:
        return
    row = session.report_order(report_id)
    if row is None:
        return
    r, order = row
    r.attempts = r.attempts or 1
    if r.attempts > MAX_ATTEMPTS:
        _fail(session, deps, r, order, f"attempts_exhausted:{r.attempts - 1}")
        return
    r.started_at = _now()
    resume = _saved_analysis(r)
    if resume is None:
        _step(session, r, STEP_CHECK)
    else:
        session.commit()
    photo = session.get_photo(order.photo_id) if order.photo_id else None
    if photo is None:
        _fail(session, deps, r, order, "photo_missing")
        return
    if photo.s3_key is None:
        _fail(session, deps, r, order, "photo_unavailable")
        return
    try:
        data = deps.load_photo(photo.s3_key)
    except Exception:
        log.exception("razbor photo load failed order=%s", order.id)
        _fail(session, deps, r, order, "photo_unavailable")
        return
    # Фото проверяется только при загрузке: после оплаты разбор его не отклоняет.
    try:
        portrait = deps.make_portrait(data) if deps.make_portrait is not None else data
        deps.save_image(image_key(order.id, PORTRAIT), portrait)
    except Exception:
        log.exception("razbor portrait failed order=%s", order.id)
        _fail(session, deps, r, order, "portrait_failed")
        return
    # Кадр для рисования готовим до анализа: шаг рисования начинается сразу с картинок,
    # а полоса готовности не стоит на месте, пока сервер вырезает фон.
    draw_src = _draw_source(deps, order, data, resume is not None)
    if resume is not None:
        # Продолжение после падения воркера: анализ уже оплачен и сохранён.
        analysis = resume
        log.info("razbor resume order=%s attempt=%s", order.id, r.attempts)
    else:
        _step(session, r, STEP_ANALYSIS)
        try:
            analysis = deps.analyze(data)
            analysis = _with_wishes(analysis, order, complete=deps.wish_complete)
        except Exception:
            log.exception("razbor analysis failed order=%s", order.id)
            _fail(session, deps, r, order, "analysis_failed")
            return
        r.report = analysis.report
        r.cost_kopecks += analysis.cost_kopecks
        r.images_total = len(analysis.jobs)
        r.images_done = 0
        r.image_keys = {}
        r.step = STEP_DRAW
        session.commit()
    keys: dict[str, str] = {}
    drawn_cache: dict[str, bytes] = {}
    failed: list[str] = []
    workers = max(1, deps.max_parallel)
    waiting: dict[str, list[DrawJob]] = {}
    saved = dict(r.image_keys or {}) if resume is not None else {}
    for j in analysis.jobs:
        if j.key in saved:
            keys[j.key] = saved[j.key]
            continue
        if j.base is not None:
            waiting.setdefault(j.base, []).append(j)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures: dict[Future[Drawn], DrawJob] = {
            pool.submit(_draw_checked, deps, draw_src, j): j
            for j in analysis.jobs
            if j.base is None and j.key not in keys
        }
        # Перекраска, чья основа уже была готова до падения.
        for base_key in [k for k in waiting if k in keys]:
            try:
                base_img = deps.load_photo(keys[base_key])
            except Exception:
                base_img = None
            for child in waiting.pop(base_key):
                if base_img is None:
                    futures[
                        pool.submit(
                            _draw_checked,
                            deps,
                            draw_src,
                            DrawJob(child.key, child.fallback or child.prompt),
                        )
                    ] = child
                else:
                    futures[pool.submit(_recolor_checked, deps, draw_src, base_img, child)] = child
        while futures:
            done, _ = wait(futures, return_when=FIRST_COMPLETED)
            for f in done:
                job = futures.pop(f)
                try:
                    drawn = f.result()
                    key = image_key(order.id, job.key)
                    deps.save_image(key, drawn.data)
                except Exception:
                    log.exception("razbor draw failed order=%s variant=%s", order.id, job.key)
                    failed.append(job.key)
                    failed.extend(k.key for k in waiting.pop(job.key, []))
                    continue
                for child in waiting.pop(job.key, []):
                    futures[pool.submit(_recolor_checked, deps, draw_src, drawn.data, child)] = (
                        child
                    )
                keys[job.key] = key
                if job.key == best_look(analysis.report, keys):
                    drawn_cache[job.key] = drawn.data
                r.images_done = len(keys)
                r.image_keys = dict(keys)
                r.cost_kopecks += drawn.cost_kopecks
                session.commit()
    # Перекраска без своей стрижки в ответе модели: такого быть не должно, но разбор не теряем.
    for orphans in waiting.values():
        failed.extend(k.key for k in orphans)
    if failed:
        # Неполный разбор не отдаём: решает человек (возврат или повтор вручную).
        _fail(session, deps, r, order, "draw_failed:" + ",".join(sorted(failed)))
        return
    map_key = _make_map(deps, order.id, r.report, keys, draw=lambda k: drawn_cache.get(k))
    if map_key is not None:
        r.image_keys = {**keys, MAKEUP_MAP: map_key}
    r.step = STEP_DONE
    r.status = "succeeded"
    r.finished_at = _now()
    r.error = None
    order.status = "fulfilled"
    session.commit()
    _cleanup(deps, order)
    if deps.notify is not None and order.user_id is not None:
        try:
            deps.notify(order)
        except Exception:
            log.exception("razbor ready mail failed order=%s", order.id)
            from app.infrastructure.alerts import client_email, safe_alert

            safe_alert(
                f"⚠️ Разбор готов, но письмо с PDF не ушло\nЗаказ {order.id}\n"
                f"Клиент: {client_email(order.user_id)}\nКод: mail_failed",
                wait=True,
            )


def best_look(report: object, image_keys: dict[str, str] | None) -> str | None:
    """Лучший образ разбора: первый образ из отчёта, у которого есть картинка."""
    looks = report.get("looks") if isinstance(report, dict) else None
    for look in looks if isinstance(looks, list) else []:
        key = look.get("key") if isinstance(look, dict) else None
        if isinstance(key, str) and key in (image_keys or {}):
            return key
    return None


def _make_map(
    deps: Deps,
    order_id: uuid.UUID,
    report: object,
    image_keys: dict[str, str] | None,
    data: bytes | None = None,
    *,
    draw: Callable[[str], bytes | None] | None = None,
) -> str | None:
    """Рисует и сохраняет карту макияжа. Любой сбой: None, сайт и PDF покажут схему лица."""
    if deps.makeup_map is None or not isinstance(report, dict):
        return None
    look = best_look(report, image_keys)
    if look is None:
        return None
    try:
        if data is None and draw is not None:
            data = draw(look)
        if data is None:
            data = deps.load_photo((image_keys or {})[look])
        jpeg = deps.makeup_map(report, data)
        if jpeg is None:
            return None
        key = f"orders/{order_id}/razbor/{MAKEUP_MAP}-{uuid.uuid4().hex[:8]}.jpg"
        deps.save_image(key, jpeg)
        return key
    except Exception:
        log.warning("razbor makeup map failed order=%s", order_id, exc_info=True)
        return None


# Метка в отчёте: карту уже пробовали нарисовать, повторять не нужно.
MAP_TRIED = "makeup_map_tried"


def backfill_makeup_maps(session: Repository, deps: Deps, limit: int = 5) -> int:
    """Карты макияжа для готовых разборов, сделанных до появления карт. Одна попытка на разбор.

    PDF собран без карты, поэтому его кэш удаляем: следующее скачивание соберёт новый.
    """
    done = 0
    for rid in session.map_candidate_ids()[:limit]:
        row = session.report_order(rid)
        if row is None:
            continue
        r, order = row
        keys = dict(r.image_keys or {})
        if not isinstance(r.report, dict) or MAKEUP_MAP in keys or r.report.get(MAP_TRIED):
            session.commit()
            continue
        report, sets = r.report, r.color_sets
        session.commit()
        key = _make_map(deps, order.id, report, keys)
        row = session.report_order(rid)
        if row is None:
            continue
        r, order = row
        if key is not None and r.purged_at is None:
            r.image_keys = {**(r.image_keys or {}), MAKEUP_MAP: key}
            done += 1
        r.report = {**(r.report or {}), MAP_TRIED: True}
        session.commit()
        if key is not None and deps.delete_image is not None:
            for p in dict.fromkeys((PDF_CACHE, pdf_cache_name(sets))):
                try:
                    deps.delete_image(f"orders/{order.id}/razbor/{p}")
                except Exception:
                    log.warning("razbor map pdf cleanup failed order=%s", order.id, exc_info=True)
    return done


def _cleanup(deps: Deps, order: Order) -> None:
    if deps.cleanup_sources is not None:
        try:
            deps.cleanup_sources(order)
        except Exception:
            log.exception("razbor source cleanup failed order=%s", order.id)


def regenerate_images(session: Repository, deps: Deps, report_id: uuid.UUID) -> int:
    """Перерисовывает картинки из очереди перегенерации, по одной за раз.

    Картинку снимаем с очереди короткой транзакцией и рисуем без блокировки строки,
    чтобы клиент мог в это время открыть разбор и нажать кнопку у другого образа.
    Счётчик списан ещё при нажатии; при сбое попытку возвращаем.
    """
    done = 0
    while True:
        row = session.report_order(report_id)
        if row is None:
            return done
        r, order = row
        queue = list(r.regen_queue or [])
        if not queue or r.status != "succeeded" or r.purged_at is not None:
            session.commit()
            return done
        variant = queue[0]
        session.commit()
        result = _regenerate_one(deps, r, order.id, variant)
        row = session.report_order(report_id)
        if row is None:
            return done
        r, order = row
        r.regen_queue = [v for v in (r.regen_queue or []) if v != variant] or None
        if result is None:
            r.regenerations_used = max(0, r.regenerations_used - 1)
            session.commit()
            continue
        data, cost, look = result
        old = (r.image_keys or {}).get(variant)
        key = f"orders/{order.id}/razbor/{variant}-{uuid.uuid4().hex[:8]}.jpg"
        try:
            deps.save_image(key, data)
        except Exception:
            log.exception("razbor regen save failed order=%s variant=%s", order.id, variant)
            r.regenerations_used = max(0, r.regenerations_used - 1)
            r.cost_kopecks += cost
            session.commit()
            continue
        r.image_keys = {**(r.image_keys or {}), variant: key}
        old_map = None
        if variant == best_look(r.report, r.image_keys):
            # Карта макияжа нарисована на этом образе: рисуем заново на новом.
            old_map = (r.image_keys or {}).get(MAKEUP_MAP)
            new_map = _make_map(deps, order.id, _with_look(r.report, look), r.image_keys, data)
            keys_now = {k: v for k, v in r.image_keys.items() if k != MAKEUP_MAP}
            r.image_keys = {**keys_now, MAKEUP_MAP: new_map} if new_map else keys_now
        # Текст образа (стрижка, оттенок, «Скажи мастеру») меняется вместе с картинкой.
        r.report = _with_look(r.report, look)
        r.cost_kopecks += cost
        session.commit()
        done += 1
        # Старая картинка и собранный PDF больше не нужны: PDF соберётся заново с новой.
        if deps.delete_image is not None:
            # С готовым набором оттенков PDF лежит под другим именем, удаляем и его.
            pdfs = dict.fromkeys((PDF_CACHE, pdf_cache_name(r.color_sets)))
            for stale in (old, old_map, *(f"orders/{order.id}/razbor/{p}" for p in pdfs)):
                if stale and stale != key:
                    try:
                        deps.delete_image(stale)
                    except Exception:
                        log.warning("razbor regen cleanup failed key=%s", stale, exc_info=True)


def _with_look(
    report: dict[str, object] | None, look: dict[str, object]
) -> dict[str, object] | None:
    old = report.get("looks") if report is not None else None
    if report is None or not isinstance(old, list):
        return report
    looks = [
        look if isinstance(lk, dict) and lk.get("key") == look.get("key") else lk for lk in old
    ]
    return {**report, "looks": looks}


def _regenerate_one(
    deps: Deps, r: OrderReport, order_id: uuid.UUID, variant: str
) -> tuple[bytes, int, dict[str, object]] | None:
    """Новый образ на месте старого: другая стрижка и другой оттенок, та же проверка похожести."""
    if deps.regen_look is None or not isinstance(r.report, dict):
        return None
    try:
        picked = deps.regen_look(r.report, variant)
    except Exception:
        log.exception("razbor regen look failed order=%s variant=%s", order_id, variant)
        return None
    if picked is None:
        return None
    look, prompt = picked
    cost = 0
    try:
        photo = deps.load_photo(image_key(order_id, DRAW_SOURCE))
    except Exception:
        # Разбор сделан до сохранения кадра: готовим кадр из копии лица заново.
        try:
            photo = deps.load_photo(image_key(order_id, PORTRAIT))
            if deps.prepare_for_draw is not None:
                prepared = deps.prepare_for_draw(photo)
                photo, cost = prepared.data, prepared.cost_kopecks
                deps.save_image(image_key(order_id, DRAW_SOURCE), photo)
        except Exception:
            log.exception("razbor regen source failed order=%s", order_id)
            return None
    try:
        drawn = _draw_checked(deps, photo, DrawJob(variant, prompt))
    except Exception:
        log.exception("razbor regen draw failed order=%s variant=%s", order_id, variant)
        return None
    return drawn.data, cost + drawn.cost_kopecks, look


@dataclass(frozen=True)
class ColorsResult:
    drawn: int
    failed_orders: tuple[uuid.UUID, ...] = ()


def draw_color_sets(session: Repository, deps: Deps, report_id: uuid.UUID) -> ColorsResult:
    """Доплата «Образ в других цветах»: готовая картинка образа перекрашивается в оттенки набора.

    Перекраска идёт дешёвой моделью поверх уже нарисованной стрижки, поэтому стрижка, одежда
    и фон остаются те же. Каждая готовая картинка сохраняется сразу: после падения воркера
    набор продолжится с недорисованных. Если оттенок не получился, набор помечается сбоем,
    заказ-доплата уходит в failed, возврат решает человек.
    """
    drawn = 0
    failed: list[uuid.UUID] = []
    while True:
        row = session.report_order(report_id)
        if row is None:
            break
        r, order = row
        sets = [dict(e) for e in r.color_sets or []]
        entry = next((e for e in sets if e.get("status") in (COLORS_QUEUED, COLORS_RUNNING)), None)
        if entry is None or r.status != "succeeded" or r.purged_at is not None:
            session.commit()
            break
        entry["status"] = COLORS_RUNNING
        r.color_sets = sets
        base_key = (r.image_keys or {}).get(str(entry.get("look")))
        have = dict(r.image_keys or {})
        session.commit()
        raw = entry.get("looks")
        looks = [lk for lk in raw if isinstance(lk, dict)] if isinstance(raw, list) else []
        todo = [lk for lk in looks if str(lk.get("key")) not in have]
        ok = base_key is not None and deps.colors_prompts is not None and bool(looks)
        sources = _colors_sources(deps, order.id, base_key) if ok and todo else None
        if todo and sources is None:
            ok = False
        made: dict[str, str] = {}
        cost = 0
        for look in todo if ok and sources else []:
            pic = _color_one(deps, sources, look) if sources else None
            if pic is None:
                ok = False
                continue
            data, price = pic
            key = f"orders/{order.id}/razbor/{look['key']}-{uuid.uuid4().hex[:8]}.jpg"
            try:
                deps.save_image(key, data)
            except Exception:
                log.exception("razbor colors save failed order=%s", order.id)
                ok = False
                cost += price
                continue
            made[str(look["key"])] = key
            cost += price
        drawn += len(made)
        row = session.report_order(report_id)
        if row is None:
            break
        r, order = row
        sets = [dict(e) for e in r.color_sets or []]
        for e in sets:
            if e.get("order_id") == entry.get("order_id"):
                e["status"] = COLORS_DONE if ok else COLORS_FAILED
        r.color_sets = sets
        r.image_keys = {**(r.image_keys or {}), **made}
        r.cost_kopecks += cost
        child = _colors_order(session, entry)
        if child is not None:
            child.status = "fulfilled" if ok else "failed"
            if not ok:
                failed.append(child.id)
        session.commit()
        if ok:
            _notify_colors(deps, order)
    return ColorsResult(drawn, tuple(failed))


def _notify_colors(deps: Deps, order: Order) -> None:
    """Готовый набор оттенков: клиенту уходит свежий PDF, первое письмо было до покупки."""
    if deps.notify_colors is None or order.user_id is None:
        return
    try:
        deps.notify_colors(order)
    except Exception:
        log.exception("razbor colors mail failed order=%s", order.id)
        from app.infrastructure.alerts import client_email, safe_alert

        safe_alert(
            f"⚠️ Набор оттенков готов, но письмо с PDF не ушло\nЗаказ {order.id}\n"
            f"Клиент: {client_email(order.user_id)}\nКод: colors_mail_failed",
            wait=True,
        )


def _colors_order(session: Repository, entry: dict[str, object]) -> Order | None:
    try:
        return session.get_order(uuid.UUID(str(entry.get("order_id"))))
    except ValueError:
        return None


def _colors_sources(
    deps: Deps, order_id: uuid.UUID, base_key: str | None
) -> tuple[bytes, bytes] | None:
    """Готовая картинка образа и кадр для проверки похожести (или копия лица)."""
    if base_key is None:
        return None
    try:
        base = deps.load_photo(base_key)
    except Exception:
        log.exception("razbor colors base failed order=%s", order_id)
        return None
    for variant in (DRAW_SOURCE, PORTRAIT):
        try:
            return base, deps.load_photo(image_key(order_id, variant))
        except Exception:
            log.warning("razbor colors source missing order=%s variant=%s", order_id, variant)
    return None


def _color_one(
    deps: Deps, sources: tuple[bytes, bytes], look: dict[str, object]
) -> tuple[bytes, int] | None:
    base, photo = sources
    assert deps.colors_prompts is not None
    try:
        recolor, fallback = deps.colors_prompts(look)
        job = DrawJob(str(look["key"]), recolor, fallback=fallback)
        pic = _recolor_checked(deps, photo, base, job)
    except Exception:
        log.exception("razbor colors draw failed variant=%s", look.get("key"))
        return None
    return pic.data, pic.cost_kopecks

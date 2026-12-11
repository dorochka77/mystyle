"""Письмо «разбор готов» с PDF во вложении."""

from app.application.auth.mail import razbor_ready_mail


def test_razbor_ready_mail_has_pdf_attachment() -> None:
    mail = razbor_ready_mail("a@b.ru", "11111111-1111-1111-1111-111111111111", b"%PDF-1.4")
    assert mail.to == "a@b.ru"
    assert "готов" in mail.subject
    assert "myfacestyle.ru/orders/" in mail.text
    assert mail.html is not None
    assert "во вложении" in mail.html
    assert "myfacestyle-razbor.pdf" in mail.html
    assert "Открыть на сайте" in mail.html
    assert len(mail.attachments) == 1
    att = mail.attachments[0]
    assert att.filename == "myfacestyle-razbor.pdf"
    assert att.data.startswith(b"%PDF")
    assert att.subtype == "pdf"


def test_ready_mail_html_has_no_unformatted_placeholders() -> None:
    mail = razbor_ready_mail("client@example.com", "order-1", b"%PDF")
    assert "{_" not in mail.html


def test_colors_mail_says_report_was_updated() -> None:
    mail = razbor_ready_mail("a@b.ru", "order-1", b"%PDF", update=True)
    assert "обновлён" in mail.subject
    assert "других оттенках" in mail.text
    assert mail.html is not None
    assert "других оттенках" in mail.html
    assert mail.attachments[0].filename == "myfacestyle-razbor.pdf"

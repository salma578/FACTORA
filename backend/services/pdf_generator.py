"""ReportLab PDF generation for FACTORA verification and analytics reports."""

from io import BytesIO
from datetime import datetime, timezone

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
)

from backend.utils.report_helpers import safe_text, valid_probability


PRIMARY = colors.HexColor("#172554")
SECONDARY = colors.HexColor("#4F46E5")
FAKE = colors.HexColor("#DC2626")
REAL = colors.HexColor("#16A34A")
GRAY = colors.HexColor("#64748B")


def _footer(canvas, document, report_id):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#CBD5E1"))
    canvas.line(18 * mm, 14 * mm, 192 * mm, 14 * mm)
    canvas.setFillColor(GRAY)
    canvas.setFont("Helvetica", 7)
    canvas.drawString(18 * mm, 9 * mm, "FACTORA - Verify Before You Believe.")
    canvas.drawCentredString(
        105 * mm,
        9 * mm,
        "AI-assisted verification is not factual truth.",
    )
    canvas.drawRightString(
        192 * mm,
        9 * mm,
        f"{report_id[:8]} | Page {document.page}",
    )
    canvas.restoreState()


def _heading(text, style):
    return Paragraph(safe_text(text), style)


def _probability_chart(fake_probability, real_probability, styles):
    if not valid_probability(fake_probability) or not valid_probability(real_probability):
        return Paragraph(
            "Confidence chart unavailable: valid class probabilities were not provided.",
            styles["BodyText"],
        )
    fake_percent = fake_probability * 100
    real_percent = real_probability * 100
    chart = Table(
        [
            ["Potentially Fake", f"{fake_percent:.1f}%"],
            ["Potentially Real", f"{real_percent:.1f}%"],
        ],
        colWidths=[75 * mm, 25 * mm],
        rowHeights=[10 * mm, 10 * mm],
    )
    chart.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), FAKE),
        ("BACKGROUND", (0, 1), (0, 1), REAL),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.white),
    ]))
    first_width = max(4 * mm, 70 * mm * fake_probability)
    second_width = max(4 * mm, 70 * mm * real_probability)
    bars = Table(
        [
            ["Potentially Fake", "", f"{fake_percent:.1f}%"],
            ["Potentially Real", "", f"{real_percent:.1f}%"],
        ],
        colWidths=[42 * mm, 55 * mm, 18 * mm],
    )
    bars.setStyle(TableStyle([
        ("BACKGROUND", (1, 0), (1, 0), FAKE),
        ("BACKGROUND", (1, 1), (1, 1), REAL),
        ("ALIGN", (2, 0), (2, -1), "RIGHT"),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("BOX", (1, 0), (1, -1), 0.5, GRAY),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return bars


def _table(rows, widths=None):
    table = Table(rows, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), PRIMARY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return table


DISCLAIMER = (
    "FACTORA is an AI-assisted news classification and information retrieval system. "
    "Its predictions are based on patterns learned from historical datasets and may be incorrect. "
    "Confidence scores do not establish factual truth. Related news articles provide additional "
    "context but do not independently verify the submitted claim. Users should consult reliable "
    "independent sources before making important decisions or sharing information."
)


class PdfGenerator:
    def generate_verification(self, data, report_id, options):
        buffer = BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=18 * mm,
            bottomMargin=18 * mm,
            title="FACTORA Verification Report",
            author="FACTORA",
        )
        styles = getSampleStyleSheet()
        styles.add(ParagraphStyle(
            name="FactoraTitle",
            parent=styles["Title"],
            textColor=PRIMARY,
            alignment=TA_CENTER,
            fontSize=20,
            leading=24,
        ))
        styles.add(ParagraphStyle(
            name="FactoraSection",
            parent=styles["Heading2"],
            textColor=PRIMARY,
            spaceBefore=10,
            spaceAfter=6,
        ))

        story = [
            Paragraph("FACTORA", styles["FactoraTitle"]),
            Paragraph("AI-Powered News Detection and Real-Time News Verification", styles["BodyText"]),
            Paragraph("Verify Before You Believe.", styles["Italic"]),
            Spacer(1, 8 * mm),
            _heading("Verification Report", styles["FactoraTitle"]),
            Spacer(1, 4 * mm),
        ]

        generated_at = datetime.now(timezone.utc)
        verification_timestamp = data.get("created_at") or data.get("timestamp")
        story.extend([
            _table([
                [Paragraph("Report information", styles["Heading3"]), ""],
                ["Report ID", report_id],
                ["Verification ID", data.get("verification_id", "Not saved")],
                ["Generated", generated_at.isoformat()],
                ["Original verification", verification_timestamp or "Unavailable"],
            ], [55 * mm, 115 * mm]),
            Spacer(1, 4 * mm),
        ])

        prediction = data.get("prediction", {})
        if not prediction and data.get("ai_prediction"):
            prediction = {
                "classification": data.get("ai_prediction"),
                "label": data.get("label"),
                "confidence": data.get("ai_confidence"),
                "probabilities": {
                    "potentially_fake": data.get("fake_news_probability"),
                    "potentially_real": data.get("real_news_probability"),
                },
                "actual_model": data.get("actual_model"),
                "requested_model": data.get("requested_model"),
                "fallback_used": data.get("fallback", False),
                "fallback_reason": data.get("fallback_reason"),
            }
        classification = prediction.get("classification") or "Unavailable"
        classification_label = "Potentially Fake" if classification == "potentially_fake" else (
            "Potentially Real" if classification == "potentially_real" else safe_text(classification)
        )
        confidence = prediction.get("confidence")
        probabilities = prediction.get("probabilities", {})

        story.append(_heading("Executive Summary", styles["FactoraSection"]))
        headline = data.get("headline", "Unavailable")
        news = data.get("news_verification", {})
        story.append(_table([
            ["Field", "Value"],
            ["Submitted headline", safe_text(headline, "Unavailable", 2000)],
            ["Predicted classification", classification_label],
            ["Model confidence", f"{confidence * 100:.1f}%" if valid_probability(confidence) else "N/A"],
            ["Actual model", prediction.get("actual_model") or "Unavailable"],
            ["Requested model", prediction.get("requested_model") or "Unavailable"],
            ["Fallback used", "Yes" if prediction.get("fallback_used") else "No"],
            ["News evidence status", news.get("status") or data.get("evidence_status") or "Unavailable"],
            ["Processing time", f"{data.get('processing_time_ms'):.1f} ms" if isinstance(data.get("processing_time_ms"), (int, float)) else "N/A"],
        ], [55 * mm, 115 * mm]))

        if options["include_article"]:
            story.append(_heading("Submitted News Information", styles["FactoraSection"]))
            article = data.get("article_preview") or data.get("article")
            if not article:
                article = "Article content was not retained or is unavailable."
            story.append(Paragraph(safe_text(article, limit=12000), styles["BodyText"]))

        if options["include_prediction"]:
            story.append(_heading("AI Prediction Results", styles["FactoraSection"]))
            story.append(_table([
                ["Field", "Value"],
                ["Predicted label", safe_text(classification)],
                ["Numeric label", str(prediction.get("label", "N/A"))],
                ["Potentially Fake probability", f"{probabilities.get('potentially_fake') * 100:.1f}%" if valid_probability(probabilities.get("potentially_fake")) else "N/A"],
                ["Potentially Real probability", f"{probabilities.get('potentially_real') * 100:.1f}%" if valid_probability(probabilities.get("potentially_real")) else "N/A"],
                ["Model confidence", f"{confidence * 100:.1f}%" if valid_probability(confidence) else "N/A"],
                ["Fallback reason", safe_text(prediction.get("fallback_reason"), "Not applicable", 1000)],
            ], [75 * mm, 95 * mm]))

        if options["include_confidence_chart"]:
            story.append(_heading("Confidence Visualization", styles["FactoraSection"]))
            story.append(_probability_chart(
                probabilities.get("potentially_fake"),
                probabilities.get("potentially_real"),
                styles,
            ))
            story.append(Paragraph(
                "Confidence represents the model's estimated class probability, not the probability that the news is factually true.",
                styles["Italic"],
            ))

        if options["include_model_info"]:
            story.append(_heading("AI Model Information", styles["FactoraSection"]))
            actual_model = prediction.get("actual_model") or "Unavailable"
            model_text = {
                "distilbert": "DistilBERT is a contextual deep-learning model using WordPiece tokenization, with a 256 WordPiece input limit.",
                "logistic_regression": "Logistic Regression uses TF-IDF text features.",
                "multinomial_naive_bayes": "Multinomial Naive Bayes uses TF-IDF text features.",
                "linear_svm_calibrated": "Calibrated Linear SVM uses TF-IDF text features and sigmoid probability calibration.",
            }.get(actual_model, "Model-specific information unavailable.")
            story.append(Paragraph(safe_text(model_text), styles["BodyText"]))

        if options["include_model_metrics"]:
            story.append(_heading("Model Performance", styles["FactoraSection"]))
            metrics = data.get("_model_performance", {})
            entries = []
            for model in metrics.get("models", []):
                if model.get("id") == actual_model:
                    test = model.get("metrics", {}).get("held_out_test")
                    validation = model.get("metrics", {}).get("validation")
                    selected = test or validation
                    split = "Held-out test" if test else "Validation"
                    entries = [
                        ["Metric", "Value"],
                        ["Evaluation split", split],
                        ["Accuracy", f"{selected.get('accuracy') * 100:.2f}%" if isinstance(selected, dict) and isinstance(selected.get("accuracy"), (int, float)) else "N/A"],
                        ["Macro F1", f"{selected.get('f1_macro') * 100:.2f}%" if isinstance(selected, dict) and isinstance(selected.get("f1_macro"), (int, float)) else "N/A"],
                        ["ROC-AUC", f"{selected.get('roc_auc') * 100:.2f}%" if isinstance(selected, dict) and isinstance(selected.get("roc_auc"), (int, float)) else "N/A"],
                    ]
                    break
            story.append(_table(entries or [["Metric", "Value"], ["Evaluation metrics", "N/A"]], [75 * mm, 95 * mm]))

        if options["include_news_evidence"]:
            story.append(_heading("Real-Time News Evidence", styles["FactoraSection"]))
            provider_status = data.get("news_api_availability") or news.get(
                "api_status"
            ) or {}
            if (
                isinstance(provider_status, dict)
                and provider_status.get("provider") == "gdelt"
            ):
                story.append(Paragraph(
                    'News metadata provided by <link href="https://www.gdeltproject.org/" color="#4F46E5">GDELT Project</link>.',
                    styles["BodyText"],
                ))
            articles = news.get("related_articles") or data.get("retrieved_articles") or []
            if not articles:
                story.append(Paragraph(
                    "No related news articles are available for this verification.",
                    styles["BodyText"],
                ))
            for article in articles[:20]:
                title = safe_text(article.get("title"), "Untitled article", 500)
                source = safe_text(article.get("source_name"), "Unknown source", 200)
                published = safe_text(article.get("published_at"), "Publication date unavailable", 100)
                description = safe_text(article.get("description"), "No description available.", 1000)
                url = article.get("url")
                story.append(Paragraph(f"<b>{title}</b>", styles["BodyText"]))
                story.append(Paragraph(f"{source} | {published}", styles["BodyText"]))
                story.append(Paragraph(description, styles["BodyText"]))
                if isinstance(url, str) and url.startswith(("http://", "https://")):
                    safe_url = safe_text(url, limit=2000)
                    story.append(Paragraph(f'<link href="{safe_url}" color="#4F46E5">Original article</link>', styles["BodyText"]))
                story.append(Spacer(1, 2 * mm))
            story.append(Paragraph(
                "Related news articles provide additional context. Their presence or absence does not independently confirm or disprove the submitted claim.",
                styles["Italic"],
            ))

        if options["include_explanation"]:
            story.append(_heading("Explainable AI", styles["FactoraSection"]))
            explanation = data.get("explanation")
            if isinstance(explanation, dict) and explanation.get("status") != "unavailable":
                features = explanation.get("important_features") or []
                story.append(_table([
                    ["Field", "Value"],
                    ["Explanation method", safe_text(explanation.get("method"), "Unavailable", 200)],
                    ["Target class", safe_text(explanation.get("target_class"), "Unavailable", 200)],
                    ["Processing time", f"{explanation.get('processing_time_ms'):.1f} ms" if isinstance(explanation.get("processing_time_ms"), (int, float)) else "N/A"],
                    ["Summary", safe_text(explanation.get("summary"), "Unavailable", 2000)],
                ], [55 * mm, 115 * mm]))
                if features:
                    feature_rows = [["Influential feature", "Contribution"]]
                    for feature in features[:15]:
                        if isinstance(feature, dict):
                            name = feature.get("feature") or feature.get("word") or feature.get("token") or "Unknown"
                            score = feature.get("contribution") or feature.get("score")
                            feature_rows.append([
                                safe_text(name, "Unknown", 500),
                                f"{score:.6f}" if isinstance(score, (int, float)) else "N/A",
                            ])
                    story.append(_table(feature_rows, [120 * mm, 50 * mm]))
            elif data.get("explanation_error"):
                story.append(Paragraph(safe_text(data["explanation_error"].get("message"), "Explanation unavailable."), styles["BodyText"]))
            else:
                story.append(Paragraph("No explanation was generated or stored for this verification.", styles["BodyText"]))

        story.append(_heading("Verification Limitations and Disclaimer", styles["FactoraSection"]))
        story.append(Paragraph(DISCLAIMER, styles["BodyText"]))
        relevant_limitations = data.get("limitations") or data.get("system_limitations") or []
        if relevant_limitations:
            story.append(Paragraph("<b>Relevant limitations:</b>", styles["BodyText"]))
            for limitation in relevant_limitations[:20]:
                story.append(Paragraph(f"- {safe_text(limitation, limit=1000)}", styles["BodyText"]))

        if options["include_metadata"]:
            story.append(_heading("Verification Metadata", styles["FactoraSection"]))
            history = data.get("history", {})
            story.append(_table([
                ["Field", "Value"],
                ["Report ID", report_id],
                ["Verification ID", safe_text(data.get("verification_id"), "Not saved", 100)],
                ["History saved", "Yes" if history.get("saved") or data.get("history_saved") else "No"],
                ["Application version", "1.0.0"],
                ["Actual model", safe_text(prediction.get("actual_model"), "Unavailable", 200)],
                ["Requested model", safe_text(prediction.get("requested_model"), "Unavailable", 200)],
            ], [55 * mm, 115 * mm]))

        doc.build(
            story,
            onFirstPage=lambda canvas, document: _footer(canvas, document, report_id),
            onLaterPages=lambda canvas, document: _footer(canvas, document, report_id),
        )
        pdf = buffer.getvalue()
        buffer.close()
        return pdf

    def generate_analytics(self, live, model_performance, filters, report_id):
        buffer = BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=18 * mm,
            bottomMargin=18 * mm,
            title="FACTORA Analytics Report",
            author="FACTORA",
        )
        styles = getSampleStyleSheet()
        styles.add(ParagraphStyle(
            name="FactoraTitle",
            parent=styles["Title"],
            textColor=PRIMARY,
            alignment=TA_CENTER,
        ))
        story = [
            Paragraph("FACTORA", styles["FactoraTitle"]),
            Paragraph("Analytics Summary Report", styles["Heading1"]),
            Paragraph("Verify Before You Believe.", styles["Italic"]),
            Spacer(1, 4 * mm),
            _table([
                ["Report ID", report_id],
                ["Generated", datetime.now(timezone.utc).isoformat()],
                ["Selected range", safe_text(filters.get("preset", "all"), "all", 100)],
                ["Model filter", safe_text(filters.get("model"), "All", 200)],
                ["Classification filter", safe_text(filters.get("classification"), "All", 200)],
            ], [55 * mm, 115 * mm]),
        ]
        totals = live.get("totals", {})
        classifications = {item["_id"]: item["count"] for item in live.get("classifications", [])}
        story.append(_heading("Live Verification Statistics", styles["Heading2"]))
        story.append(_table([
            ["Metric", "Value"],
            ["Total saved verifications", str(totals.get("total", 0))],
            ["Potentially fake", str(classifications.get("potentially_fake", 0))],
            ["Potentially real", str(classifications.get("potentially_real", 0))],
            ["Average confidence", f"{totals.get('average_confidence') * 100:.1f}%" if isinstance(totals.get("average_confidence"), (int, float)) else "N/A"],
            ["Average processing time", f"{totals.get('average_processing_time_ms'):.1f} ms" if isinstance(totals.get("average_processing_time_ms"), (int, float)) else "N/A"],
            ["Bookmarks", str(totals.get("bookmarked", 0))],
        ], [75 * mm, 95 * mm]))
        story.append(_heading("Model Usage", styles["Heading2"]))
        usage_rows = [["Model", "Verifications", "Average confidence", "Average processing"]]
        names = {
            "logistic_regression": "Logistic Regression",
            "multinomial_naive_bayes": "Naive Bayes",
            "linear_svm_calibrated": "Calibrated Linear SVM",
            "distilbert": "DistilBERT",
        }
        for item in live.get("models", []):
            avg = item.get("avg_confidence")
            processing = item.get("avg_processing")
            usage_rows.append([
                names.get(item["_id"], safe_text(item["_id"], "Unknown", 200)),
                str(item.get("count", 0)),
                f"{avg * 100:.1f}%" if isinstance(avg, (int, float)) else "N/A",
                f"{processing:.1f} ms" if isinstance(processing, (int, float)) else "N/A",
            ])
        story.append(_table(usage_rows, [55 * mm, 35 * mm, 40 * mm, 40 * mm]))
        story.append(_heading("Offline Model Performance", styles["Heading2"]))
        performance_rows = [["Model", "Split", "Accuracy", "Macro F1", "ROC-AUC"]]
        for model in model_performance.get("models", []):
            test = model.get("metrics", {}).get("held_out_test")
            validation = model.get("metrics", {}).get("validation")
            selected = test or validation
            split = "Held-out test" if test else "Validation" if validation else "N/A"
            performance_rows.append([
                model.get("display_name", "Unknown"),
                split,
                f"{selected.get('accuracy') * 100:.2f}%" if isinstance(selected, dict) and isinstance(selected.get("accuracy"), (int, float)) else "N/A",
                f"{selected.get('f1_macro') * 100:.2f}%" if isinstance(selected, dict) and isinstance(selected.get("f1_macro"), (int, float)) else "N/A",
                f"{selected.get('roc_auc') * 100:.2f}%" if isinstance(selected, dict) and isinstance(selected.get("roc_auc"), (int, float)) else "N/A",
            ])
        story.append(_table(performance_rows, [48 * mm, 38 * mm, 30 * mm, 30 * mm, 24 * mm]))
        story.append(_heading("News Sources", styles["Heading2"]))
        source_rows = [["Source", "References"]]
        for source in live.get("sources", [])[:20]:
            source_rows.append([safe_text(source["_id"], "Unknown", 500), str(source.get("references", 0))])
        story.append(_table(source_rows, [130 * mm, 40 * mm]))
        story.append(_heading("Disclaimer", styles["Heading2"]))
        story.append(Paragraph(DISCLAIMER, styles["BodyText"]))
        doc.build(
            story,
            onFirstPage=lambda canvas, document: _footer(canvas, document, report_id),
            onLaterPages=lambda canvas, document: _footer(canvas, document, report_id),
        )
        pdf = buffer.getvalue()
        buffer.close()
        return pdf

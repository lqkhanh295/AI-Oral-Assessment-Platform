"use client";

import { useEffect, useState } from "react";
import { api } from "./api";

type AnalyticsData = {
  summary: {
    total_sessions: number;
    graded_count: number;
    avg_score: number | null;
    pass_rate: number | null;
    review_required_count: number;
  };
  score_buckets: { label: string; count: number }[];
  lo_attainment: {
    lo_id: string;
    label: string;
    avg_score: number;
    count: number;
  }[];
  terminology_categories: { category: string; count: number }[];
  top_terminology: {
    term: string;
    category: string;
    count: number;
    needs_review_count: number;
  }[];
};

export type ExportRow = {
  student_name: string;
  student_number: string | null;
  email: string | null;
  exam_name?: string | null;
  status: string;
  ai_score?: number | null;
  final_score: number | null;
};

function escapeHtml(text: string) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export function exportResultsPdf(
  courseName: string,
  rows: ExportRow[],
  analytics: AnalyticsData | null,
) {
  const popup = window.open("", "_blank", "width=960,height=760");
  if (!popup) return;
  const generatedAt = new Date().toLocaleString("vi-VN");
  const tableRows = rows
    .map(
      (r, idx) => `
      <tr>
        <td>${idx + 1}</td>
        <td>${escapeHtml(r.student_name)}</td>
        <td>${escapeHtml(r.student_number || r.email || "—")}</td>
        <td>${escapeHtml(r.exam_name || "—")}</td>
        <td>${escapeHtml(r.status)}</td>
        <td>${r.ai_score != null ? r.ai_score : "—"}</td>
        <td><strong>${r.final_score != null ? r.final_score : "—"}</strong></td>
      </tr>`,
    )
    .join("");

  const html = `<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<title>Báo cáo điểm - ${escapeHtml(courseName)}</title>
<style>
  body { font-family: Arial, sans-serif; color: #111827; padding: 24px; }
  h1 { font-size: 20px; margin: 0 0 6px; }
  .meta { color: #4b5563; font-size: 13px; margin-bottom: 16px; }
  .cards { display: flex; gap: 12px; margin-bottom: 18px; }
  .card { border: 1px solid #d1d5db; border-radius: 6px; padding: 10px 14px; flex: 1; }
  .card small { display: block; color: #6b7280; font-size: 11px; }
  .card strong { font-size: 18px; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  th, td { border: 1px solid #d1d5db; padding: 6px 8px; text-align: left; }
  th { background: #f3f4f6; }
  @media print { button { display: none; } }
</style>
</head>
<body>
  <button onclick="window.print()" style="margin-bottom:12px;padding:6px 12px;">In / Lưu thành PDF</button>
  <h1>Báo cáo Kết quả Thi Vấn Đáp — ${escapeHtml(courseName)}</h1>
  <div class="meta">Ngày xuất: ${escapeHtml(generatedAt)} · Tổng số sinh viên hiển thị: ${rows.length}</div>
  ${
    analytics
      ? `<div class="cards">
          <div class="card"><small>Tổng lượt thi</small><strong>${analytics.summary.total_sessions}</strong></div>
          <div class="card"><small>Điểm trung bình</small><strong>${analytics.summary.avg_score ?? "—"}</strong></div>
          <div class="card"><small>Tỷ lệ đạt (≥ 5.0)</small><strong>${analytics.summary.pass_rate != null ? analytics.summary.pass_rate + "%" : "—"}</strong></div>
          <div class="card"><small>Bài cần giảng viên duyệt</small><strong>${analytics.summary.review_required_count}</strong></div>
        </div>`
      : ""
  }
  <table>
    <thead>
      <tr><th>#</th><th>Sinh viên</th><th>MSSV / Email</th><th>Đề thi</th><th>Trạng thái</th><th>Điểm AI</th><th>Điểm chính thức</th></tr>
    </thead>
    <tbody>${tableRows}</tbody>
  </table>
  <script>window.onload = () => setTimeout(() => window.print(), 200);</script>
</body>
</html>`;
  popup.document.open();
  popup.document.write(html);
  popup.document.close();
}

export function ResultsAnalytics({
  courseId,
  courseName,
  examId,
  rows,
}: {
  courseId: string;
  courseName: string;
  examId: string;
  rows: ExportRow[];
}) {
  const [analytics, setAnalytics] = useState<AnalyticsData | null>(null);

  useEffect(() => {
    if (!courseId) return;
    let active = true;
    const qs = examId ? `?exam_id=${encodeURIComponent(examId)}` : "";
    api<AnalyticsData>(`/admin/courses/${courseId}/analytics${qs}`)
      .then((res) => {
        if (active) setAnalytics(res);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [courseId, examId, rows.length]);

  if (!analytics) return null;

  const maxBucket = Math.max(1, ...analytics.score_buckets.map((b) => b.count));

  return (
    <div
      style={{
        border: "1px solid #e5e7eb",
        borderRadius: 10,
        padding: "1rem",
        marginBottom: "1rem",
        background: "#f9fafb",
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: "0.75rem",
          gap: "0.75rem",
          flexWrap: "wrap",
        }}
      >
        <div>
          <strong style={{ fontSize: "1rem" }}>
            Phân tích kết quả & Thuật ngữ
          </strong>
          <div className="muted" style={{ fontSize: "0.82rem" }}>
            Lượt thi: {analytics.summary.total_sessions} · ĐTB:{" "}
            {analytics.summary.avg_score ?? "—"} · Đạt (≥5.0):{" "}
            {analytics.summary.pass_rate != null
              ? `${analytics.summary.pass_rate}%`
              : "—"}{" "}
            · Cần duyệt: {analytics.summary.review_required_count}
          </div>
        </div>
        <button
          type="button"
          className="button secondary"
          onClick={() => exportResultsPdf(courseName, rows, analytics)}
        >
          Xuất báo cáo PDF
        </button>
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
          gap: "1rem",
        }}
      >
        <div>
          <div style={{ fontSize: "0.82rem", fontWeight: 600, marginBottom: "0.4rem" }}>
            Phân bố điểm (0–10)
          </div>
          {analytics.score_buckets.map((b) => (
            <div
              key={b.label}
              style={{
                display: "flex",
                alignItems: "center",
                gap: "0.5rem",
                fontSize: "0.8rem",
                marginBottom: "0.25rem",
              }}
            >
              <span style={{ width: 42 }}>{b.label}</span>
              <div
                style={{
                  flex: 1,
                  background: "#e5e7eb",
                  height: 10,
                  borderRadius: 4,
                  overflow: "hidden",
                }}
              >
                <div
                  style={{
                    width: `${Math.round((b.count / maxBucket) * 100)}%`,
                    background: "#4f46e5",
                    height: "100%",
                  }}
                />
              </div>
              <span style={{ width: 24, textAlign: "right" }}>{b.count}</span>
            </div>
          ))}
        </div>

        {analytics.lo_attainment.length > 0 && (
          <div>
            <div style={{ fontSize: "0.82rem", fontWeight: 600, marginBottom: "0.4rem" }}>
              Mức đạt Chuẩn đầu ra (LO)
            </div>
            {analytics.lo_attainment.map((lo) => (
              <div
                key={lo.lo_id}
                style={{ fontSize: "0.8rem", marginBottom: "0.3rem" }}
              >
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span>{lo.label}</span>
                  <strong>{lo.avg_score}/10</strong>
                </div>
                <div
                  style={{
                    background: "#e5e7eb",
                    height: 8,
                    borderRadius: 4,
                    overflow: "hidden",
                  }}
                >
                  <div
                    style={{
                      width: `${Math.min(100, Math.round((lo.avg_score / 10) * 100))}%`,
                      background: lo.avg_score >= 5 ? "#16a34a" : "#dc2626",
                      height: "100%",
                    }}
                  />
                </div>
              </div>
            ))}
          </div>
        )}

        {analytics.top_terminology.length > 0 && (
          <div>
            <div style={{ fontSize: "0.82rem", fontWeight: 600, marginBottom: "0.4rem" }}>
              Thuật ngữ ghi nhận nhiều / cần lưu ý
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem" }}>
              {analytics.top_terminology.map((t) => (
                <span
                  key={t.term}
                  style={{
                    fontSize: "0.75rem",
                    padding: "0.15rem 0.45rem",
                    borderRadius: 5,
                    background: t.needs_review_count > 0 ? "#fef3c7" : "#e0e7ff",
                    color: t.needs_review_count > 0 ? "#92400e" : "#1e40af",
                  }}
                >
                  {t.term} ({t.count})
                  {t.needs_review_count > 0
                    ? ` · ⚠️${t.needs_review_count}`
                    : ""}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

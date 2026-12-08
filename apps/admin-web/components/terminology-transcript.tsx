"use client";
import type { ReactNode } from "react";
import type { TerminologyAssessment, TerminologyTerm } from "./api";

const CATEGORY_STYLE: Record<
  TerminologyTerm["category"],
  { bg: string; fg: string; label: string }
> = {
  "Testing Techniques": {
    bg: "#dbeafe",
    fg: "#1e40af",
    label: "Kỹ thuật kiểm thử",
  },
  "Test Levels/Phases": {
    bg: "#dcfce7",
    fg: "#166534",
    label: "Mức độ / Giai đoạn",
  },
  "Test Artifacts/Work Products": {
    bg: "#f3e8ff",
    fg: "#6b21a8",
    label: "Tài liệu / Sản phẩm",
  },
  "Defect & Execution Management": {
    bg: "#fee2e2",
    fg: "#991b1b",
    label: "Lỗi & Thực thi",
  },
  "Quality Types/Metrics": {
    bg: "#fef3c7",
    fg: "#92400e",
    label: "Chất lượng & Độ đo",
  },
  "Topic Key Concepts": {
    bg: "#dbeafe",
    fg: "#1e40af",
    label: "Từ khóa chủ đề",
  },
  "Academic & Business Vocabulary": {
    bg: "#f3e8ff",
    fg: "#6b21a8",
    label: "Từ vựng chuyên ngành / học thuật",
  },
  "Discourse & Coherence Markers": {
    bg: "#dcfce7",
    fg: "#166534",
    label: "Từ nối & Mạch lạc",
  },
  "Collocations & Idioms": {
    bg: "#fef3c7",
    fg: "#92400e",
    label: "Cụm từ & Diễn đạt",
  },
};

export function TerminologyTranscript({
  transcript,
  terminology,
}: {
  transcript?: string | null;
  terminology?: TerminologyAssessment | null;
}) {
  if (!transcript) {
    return <p className="transcript">Chưa có câu trả lời</p>;
  }

  const terms = (terminology?.terms || [])
    .filter(
      (t) =>
        t.start >= 0 &&
        t.end > t.start &&
        t.end <= transcript.length,
    )
    .sort((a, b) => a.start - b.start);

  if (!terms.length) {
    return <p className="transcript">{transcript}</p>;
  }

  const nodes: ReactNode[] = [];
  let cursor = 0;

  for (const t of terms) {
    if (t.start < cursor) continue;
    if (t.start > cursor) {
      nodes.push(transcript.slice(cursor, t.start));
    }
    const style = CATEGORY_STYLE[t.category] || {
      bg: "#e5e7eb",
      fg: "#111827",
      label: t.category,
    };
    nodes.push(
      <mark
        key={`${t.start}-${t.end}`}
        title={`${t.canonical_form} (${style.label}) · Tin cậy: ${Math.round(t.confidence * 100)}%${t.needs_review ? " · Cần đối chiếu (<75%)" : ""}\n${t.reasoning}`}
        style={{
          backgroundColor: style.bg,
          color: style.fg,
          padding: "0.08rem 0.35rem",
          borderRadius: 4,
          fontWeight: 600,
          border: t.needs_review ? "1px dashed #b45309" : "none",
          marginInline: "0.1rem",
        }}
      >
        {transcript.slice(t.start, t.end)}{" "}
        <span style={{ fontSize: "0.75em", opacity: 0.85 }}>
          ({Math.round(t.confidence * 100)}%)
        </span>
      </mark>,
    );
    cursor = t.end;
  }

  if (cursor < transcript.length) {
    nodes.push(transcript.slice(cursor));
  }

  return (
    <div>
      <p className="transcript">{nodes}</p>
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "0.4rem",
          marginTop: "0.5rem",
          marginBottom: "0.5rem",
        }}
      >
        {terms.map((t, idx) => {
          const style = CATEGORY_STYLE[t.category] || {
            bg: "#e5e7eb",
            fg: "#111827",
            label: t.category,
          };
          return (
            <span
              key={`${t.term}-${idx}`}
              title={t.reasoning}
              style={{
                background: style.bg,
                color: style.fg,
                fontSize: "0.78rem",
                padding: "0.2rem 0.5rem",
                borderRadius: 6,
                border: t.needs_review ? "1px dashed #b45309" : "none",
              }}
            >
              <strong>{t.canonical_form}</strong> · {style.label} ·{" "}
              {Math.round(t.confidence * 100)}%
              {t.needs_review ? " ⚠️" : ""}
            </span>
          );
        })}
      </div>
    </div>
  );
}

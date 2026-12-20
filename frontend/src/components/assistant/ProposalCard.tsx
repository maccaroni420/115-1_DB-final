import { Alert, Button, Card, Select, Space, Steps, Tag, Typography } from "antd";
import { useState } from "react";

import type { Proposal, ProposalStatus } from "../../api/assistant";
import { ATTRIBUTION } from "../../lib/labels";

const STATUS_TAG: Record<ProposalStatus, { text: string; color: string }> = {
  PENDING: { text: "AI 提案．尚未寫入", color: "orange" },
  CONFIRMING: { text: "寫入中", color: "processing" },
  CONFIRMED: { text: "已寫入", color: "green" },
  CANCELLED: { text: "已取消", color: "default" },
  EXPIRED: { text: "已逾時", color: "default" },
  FAILED: { text: "寫入失敗", color: "red" },
};

/**
 * 一張提案卡：把「理解 → 確認 → 寫入」三個階段做得看得見。
 * 確認時只送提案編號與選擇題答案，欄位內容由伺服器套用存好的版本。
 */
export function ProposalCard({
  proposal,
  busy,
  onConfirm,
  onCancel,
}: {
  proposal: Proposal;
  busy: boolean;
  onConfirm: (choices?: Record<string, number>) => void;
  onCancel: () => void;
}) {
  const [chosen, setChosen] = useState<Record<string, number>>({});
  const pending = proposal.status === "PENDING";
  const missingChoice = (proposal.choices ?? []).some((c) => chosen[c.field] === undefined);
  const step = proposal.status === "CONFIRMED" ? 3 : 1;
  const tag = STATUS_TAG[proposal.status];
  const showAttribution = proposal.op === "add_diet" || proposal.op === "end_diet";

  return (
    <Card size="small" style={{ marginTop: 8, borderColor: pending ? "#fa8c16" : undefined }}>
      <Steps
        size="small"
        current={step}
        status={proposal.status === "FAILED" ? "error" : proposal.status === "CONFIRMED" ? "finish" : "process"}
        items={[{ title: "理解" }, { title: "確認" }, { title: "寫入" }]}
        style={{ marginBottom: 8 }}
      />
      <Space style={{ justifyContent: "space-between", width: "100%" }}>
        <Typography.Text strong>
          {proposal.title}
          {proposal.pet_name ? `｜${proposal.pet_name}` : ""}
        </Typography.Text>
        <Tag color={tag.color}>{tag.text}</Tag>
      </Space>
      <Typography.Paragraph type="secondary" style={{ fontSize: 12, margin: "4px 0 8px" }}>
        「{proposal.quote}」
      </Typography.Paragraph>
      <table style={{ width: "100%", fontSize: 13, borderCollapse: "collapse" }}>
        <tbody>
          {proposal.changes.map((c) => (
            <tr key={c.field} style={{ borderTop: "1px solid #f0f0f0" }}>
              <td style={{ padding: "4px 4px 4px 0", whiteSpace: "nowrap", color: "#666" }}>{c.label}</td>
              <td style={{ padding: 4 }}>
                {c.before !== null && (
                  <Typography.Text type="secondary" delete={proposal.status === "CONFIRMED"}>
                    {c.before} →{" "}
                  </Typography.Text>
                )}
                <Typography.Text strong>{c.after ?? "—"}</Typography.Text>
                {c.inferred && (
                  <Tag color="purple" style={{ marginLeft: 4, fontSize: 11 }}>
                    AI 推估
                  </Tag>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {proposal.warnings.map((w) => (
        <Alert key={w} type="warning" showIcon message={w} style={{ marginTop: 6, padding: "2px 8px", fontSize: 12 }} />
      ))}
      {pending &&
        (proposal.choices ?? []).map((c) => (
          <div key={c.field} style={{ marginTop: 8 }}>
            <Typography.Text style={{ fontSize: 12 }}>請選擇{c.label}：</Typography.Text>
            <Select
              size="small"
              style={{ width: "100%" }}
              placeholder={`選擇${c.label}`}
              options={c.options.map((o) => ({ value: o.id, label: o.label }))}
              onChange={(v: number) => setChosen((prev) => ({ ...prev, [c.field]: v }))}
            />
          </div>
        ))}
      {pending && (
        <Space style={{ marginTop: 10 }}>
          <Button
            type="primary"
            size="small"
            loading={busy}
            disabled={missingChoice}
            onClick={() => onConfirm(proposal.choices ? chosen : undefined)}
          >
            確認寫入
          </Button>
          <Button size="small" disabled={busy} onClick={onCancel}>
            取消
          </Button>
        </Space>
      )}
      {showAttribution && (
        <Typography.Paragraph type="secondary" style={{ fontSize: 11, margin: "8px 0 0" }}>
          {ATTRIBUTION}
        </Typography.Paragraph>
      )}
    </Card>
  );
}

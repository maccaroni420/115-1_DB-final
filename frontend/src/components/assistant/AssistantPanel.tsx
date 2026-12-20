import { CloseOutlined, SendOutlined } from "@ant-design/icons";
import { useQueryClient } from "@tanstack/react-query";
import { Alert, App, Button, Card, Input, Space, Spin, Typography } from "antd";
import { useEffect, useRef, useState } from "react";

import { assistantApi, type HistoryItem, type PetRef, type Proposal } from "../../api/assistant";
import { ApiError } from "../../api/client";
import { DISCLAIMER } from "../../lib/labels";
import { ProposalCard } from "./ProposalCard";

interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  text: string;
  proposals?: Proposal[];
  petChoices?: PetRef[] | null;
  /** 需要選寵物時，記住原句，選好後用同一句話加上 pet_id 重送 */
  retryText?: string;
}

const STATUS_MESSAGE: Record<string, string> = {
  PROPOSAL_NOT_PENDING: "這項提案已經處理過（已確認、已取消或已被新的提案取代）。",
  PROPOSAL_EXPIRED: "這項提案已逾時，請重新說一次。",
};

let nextId = 1;

/** 對話面板。對話只存在畫面上（重新整理就清空），不寫進 storage。 */
export function AssistantPanel({ petId, onClose }: { petId: number | null; onClose: () => void }) {
  const { message } = App.useApp();
  const queryClient = useQueryClient();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const updateProposal = (updated: Proposal) =>
    setMessages((prev) =>
      prev.map((m) => ({
        ...m,
        proposals: m.proposals?.map((p) => (p.proposal_id === updated.proposal_id ? updated : p)),
      })),
    );

  async function send(content: string, targetPet: number | null, echo = true) {
    const history: HistoryItem[] = messages.slice(-6).map((m) => ({ role: m.role, text: m.text.slice(0, 500) }));
    if (echo) setMessages((prev) => [...prev, { id: nextId++, role: "user", text: content }]);
    setSending(true);
    try {
      const r = await assistantApi.sendMessage({ text: content, pet_id: targetPet, history });
      setMessages((prev) => {
        // 新提案會取代同一隻寵物尚未處理的舊提案（伺服器已標為取消），畫面同步更新
        const replaced = new Set(r.proposals.map((p) => p.pet_id));
        const updated = prev.map((m) => ({
          ...m,
          proposals: m.proposals?.map((p) =>
            p.status === "PENDING" && replaced.has(p.pet_id) ? { ...p, status: "CANCELLED" as const } : p,
          ),
        }));
        return [
          ...updated,
          {
            id: nextId++,
            role: "assistant",
            text: r.reply,
            proposals: r.proposals,
            petChoices: r.pet_choices,
            retryText: r.pet_choices ? content : undefined,
          },
        ];
      });
    } catch (e) {
      setMessages((prev) => [
        ...prev,
        { id: nextId++, role: "assistant", text: (e as ApiError).message || "我現在沒辦法處理這句話，請改用頁面上的表單。" },
      ]);
    } finally {
      setSending(false);
    }
  }

  function submit() {
    const content = text.trim();
    if (!content || sending) return;
    setText("");
    void send(content, petId);
  }

  async function confirm(p: Proposal, choices?: Record<string, number>) {
    setBusyId(p.proposal_id);
    try {
      const r = await assistantApi.confirm(p.proposal_id, choices);
      updateProposal(r.proposal);
      message.success(r.notice);
      // 讓這隻寵物的詳情、紀錄、健康狀況、飲食、推薦與寵物列表重新抓取
      void queryClient.invalidateQueries({ queryKey: ["pet", p.pet_id] });
      void queryClient.invalidateQueries({ queryKey: ["pets"] });
    } catch (e) {
      const err = e as ApiError;
      if (err.code === "PROPOSAL_NOT_PENDING") updateProposal({ ...p, status: "CANCELLED" });
      else if (err.code === "PROPOSAL_EXPIRED") updateProposal({ ...p, status: "EXPIRED" });
      else if (err.status !== 422) updateProposal({ ...p, status: "FAILED" });
      message.warning(STATUS_MESSAGE[err.code] ?? err.message);
    } finally {
      setBusyId(null);
    }
  }

  async function cancel(p: Proposal) {
    setBusyId(p.proposal_id);
    try {
      updateProposal((await assistantApi.cancel(p.proposal_id)).proposal);
    } catch (e) {
      const err = e as ApiError;
      message.warning(STATUS_MESSAGE[err.code] ?? err.message);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <Card
      size="small"
      title="AI 助理"
      extra={<Button type="text" size="small" icon={<CloseOutlined />} onClick={onClose} aria-label="關閉" />}
      style={{
        position: "fixed", right: 24, bottom: 88, width: 380, maxWidth: "calc(100vw - 32px)", height: 560,
        maxHeight: "calc(100vh - 120px)", zIndex: 1000, display: "flex", flexDirection: "column",
        boxShadow: "0 6px 24px rgba(0,0,0,0.18)",
      }}
      styles={{ body: { flex: 1, display: "flex", flexDirection: "column", minHeight: 0, padding: 12 } }}
    >
      <Alert type="info" message={DISCLAIMER} style={{ fontSize: 11, padding: "4px 8px", marginBottom: 8 }} />
      <div style={{ flex: 1, overflowY: "auto", paddingRight: 4 }}>
        {messages.length === 0 && (
          <Typography.Paragraph type="secondary" style={{ fontSize: 13 }}>
            用一句話告訴我寵物的近況，例如「今天 5.2 公斤，食慾有點差」「從今天開始每天吃 80 克某某飼料」。
            我會先整理成提案，<b>你按確認後才會寫入</b>。
          </Typography.Paragraph>
        )}
        {messages.map((m) => (
          <div key={m.id} style={{ marginBottom: 10, textAlign: m.role === "user" ? "right" : "left" }}>
            <div
              style={{
                display: "inline-block", maxWidth: "90%", padding: "6px 10px", borderRadius: 10, textAlign: "left",
                whiteSpace: "pre-wrap", background: m.role === "user" ? "#1677ff" : "#f5f5f5",
                color: m.role === "user" ? "#fff" : undefined, fontSize: 13,
              }}
            >
              {m.text}
            </div>
            {m.petChoices && (
              <Space wrap style={{ marginTop: 6 }}>
                {m.petChoices.map((pet) => (
                  <Button key={pet.pet_id} size="small" disabled={sending}
                          onClick={() => void send(m.retryText ?? "", pet.pet_id, false)}>
                    {pet.pet_name}
                  </Button>
                ))}
              </Space>
            )}
            {m.proposals?.map((p) => (
              <ProposalCard
                key={p.proposal_id}
                proposal={p}
                busy={busyId === p.proposal_id}
                onConfirm={(choices) => void confirm(p, choices)}
                onCancel={() => void cancel(p)}
              />
            ))}
          </div>
        ))}
        {sending && <Spin size="small" tip="整理中…" style={{ display: "block", margin: 8 }} />}
        <div ref={bottom} />
      </div>
      <Space.Compact style={{ marginTop: 8 }}>
        <Input.TextArea
          value={text}
          maxLength={500}
          autoSize={{ minRows: 1, maxRows: 3 }}
          placeholder="輸入寵物的近況（Enter 送出）"
          onChange={(e) => setText(e.target.value)}
          onPressEnter={(e) => {
            if (!e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
        />
        <Button type="primary" icon={<SendOutlined />} loading={sending} onClick={submit} aria-label="送出" />
      </Space.Compact>
    </Card>
  );
}

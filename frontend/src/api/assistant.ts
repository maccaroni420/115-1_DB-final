import { api } from "./client";

// ---------------------------------------------------------------- AI 助理（提案 → 確認 → 寫入）

export type ProposalStatus = "PENDING" | "CONFIRMING" | "CONFIRMED" | "CANCELLED" | "EXPIRED" | "FAILED";

export interface ProposalChange {
  field: string;
  label: string;
  before: string | null;
  after: string | null;
  /** AI 從口語推估的值（食慾、便便、體態、活動量），卡片上標示「AI 推估」 */
  inferred: boolean;
}

export interface ProposalChoice {
  field: string;
  label: string;
  options: { id: number; label: string }[];
}

export interface Proposal {
  proposal_id: string;
  op: "add_record" | "update_pet" | "add_condition" | "resolve_condition" | "add_diet" | "end_diet";
  pet_id: number;
  pet_name: string | null;
  title: string;
  quote: string;
  changes: ProposalChange[];
  warnings: string[];
  choices: ProposalChoice[] | null;
  status: ProposalStatus;
  expires_at: string;
}

export interface PetRef {
  pet_id: number;
  pet_name: string;
}

export interface AssistantReply {
  reply: string;
  pet: PetRef | null;
  proposals: Proposal[];
  pet_choices: PetRef[] | null;
}

export interface HistoryItem {
  role: "user" | "assistant";
  text: string;
}

// LLM 可能要十幾秒（失敗還會重試一次），這兩個請求放寬逾時
const SLOW = { timeout: 60000 };

export const assistantApi = {
  status: () => api.get<{ enabled: boolean }>("/assistant/status").then((r) => r.data),
  sendMessage: (data: { text: string; pet_id: number | null; history: HistoryItem[] }) =>
    api.post<AssistantReply>("/assistant/messages", data, SLOW).then((r) => r.data),
  confirm: (proposalId: string, choices?: Record<string, number>) =>
    api
      .post<{ proposal: Proposal; notice: string }>(
        `/assistant/proposals/${proposalId}/confirm`,
        choices ? { choices } : {},
        SLOW,
      )
      .then((r) => r.data),
  cancel: (proposalId: string) =>
    api.post<{ proposal: Proposal }>(`/assistant/proposals/${proposalId}/cancel`).then((r) => r.data),
};

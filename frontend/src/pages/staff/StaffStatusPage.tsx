import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Card, Descriptions, Form, Input, Steps, Table, Tag } from "antd";
import dayjs from "dayjs";

import { Application, staffApi } from "../../api/workflow";
import { isActiveStaff, useAuth } from "../../auth/AuthContext";
import { ACCOUNT_STATUS, PARTNER_STATUS } from "../../lib/labels";
import { useApiError } from "../../lib/useApiError";

export const APPLICATION_RESULT: Record<string, { text: string; color: string }> = {
  PENDING: { text: "審核中", color: "orange" },
  APPROVED: { text: "已核准", color: "green" },
  REJECTED: { text: "已退件", color: "red" },
};

/** Staff 的帳號與申請狀態。註冊時已自動送出申請；被駁回時可在這裡重新申請。 */
export function StaffStatusPage() {
  const { account, refresh } = useAuth();
  const queryClient = useQueryClient();
  const onError = useApiError();
  const applications = useQuery({ queryKey: ["staff-applications"], queryFn: staffApi.applications, refetchInterval: 15_000 });
  const submit = useMutation({
    mutationFn: (v: { proof_url?: string }) => staffApi.submitApplication(v.proof_url?.trim() || undefined),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["staff-applications"] });
      refresh();
    },
    onError,
  });
  if (!account) return null;

  const partner = account.partner_status ?? "NONE";
  const shelterApproved = partner === "APPROVED";
  const accountActive = account.status === "ACTIVE";
  const mine = (applications.data ?? []).filter((a) => a.applicant_email === account.email);
  const myPending = mine.some((a) => a.result === "PENDING");
  const canApply = account.status === "PENDING" && !myPending && !applications.isLoading;

  return (
    <Card title="收容所合作狀態" style={{ maxWidth: 820 }}
      extra={<Button onClick={() => { refresh(); void applications.refetch(); }}>重新整理</Button>}>
      <Steps current={!shelterApproved ? 1 : !accountActive ? 2 : 3} style={{ marginBottom: 24 }}
        items={[{ title: "註冊員工帳號" }, { title: "收容所成為合作夥伴" }, { title: "帳號通過審核" }]} />
      <Descriptions column={1} size="small" bordered style={{ marginBottom: 16 }}>
        <Descriptions.Item label="所屬收容所">{account.shelter_name}</Descriptions.Item>
        <Descriptions.Item label="收容所合作狀態"><Tag color={shelterApproved ? "green" : "orange"}>{PARTNER_STATUS[partner]}</Tag></Descriptions.Item>
        <Descriptions.Item label="帳號狀態"><Tag color={accountActive ? "green" : "orange"}>{ACCOUNT_STATUS[account.status]}</Tag></Descriptions.Item>
      </Descriptions>

      {isActiveStaff(account) ? (
        <Alert type="success" showIcon message="帳號已啟用，可以使用收容所功能。" />
      ) : partner === "SUSPENDED" ? (
        <Alert type="error" showIcon message="所屬收容所的合作已被停用" description="停用期間無法使用收容所功能，請與平台管理者聯絡。" />
      ) : myPending ? (
        <Alert type="info" showIcon message="你的申請審核中"
          description={shelterApproved ? "所屬收容所已是合作夥伴，管理者確認你的員工身分後就會啟用帳號。"
            : "這筆申請同時是收容所的合作申請；審核通過後，收容所成為合作夥伴、你的帳號也一併啟用。"} />
      ) : (
        <Alert type="warning" showIcon message="你的申請未通過" description="請補充證明文件後重新申請。" />
      )}

      {canApply && (
        <Form layout="vertical" onFinish={submit.mutate} style={{ marginTop: 16 }}>
          <Form.Item name="proof_url" label="證明文件網址" rules={[{ type: "url", message: "請輸入 http 或 https 開頭的網址" }, { max: 255 }]}>
            <Input placeholder="例如：機關公文或在職證明的雲端連結" />
          </Form.Item>
          <Button type="primary" htmlType="submit" loading={submit.isPending}>重新申請</Button>
        </Form>
      )}

      <Table<Application>
        style={{ marginTop: 24 }}
        size="small"
        rowKey="app_id"
        title={() => "本收容所的申請紀錄"}
        loading={applications.isLoading}
        dataSource={applications.data}
        pagination={false}
        locale={{ emptyText: "尚無申請紀錄" }}
        columns={[
          { title: "送出時間", dataIndex: "submitted_at", render: (t: string) => dayjs(t).format("YYYY-MM-DD HH:mm") },
          { title: "申請人", dataIndex: "applicant_name" },
          { title: "結果", dataIndex: "result", render: (r: string) => <Tag color={APPLICATION_RESULT[r].color}>{APPLICATION_RESULT[r].text}</Tag> },
          { title: "審核意見", dataIndex: "review_note" },
          { title: "審核時間", dataIndex: "reviewed_at", render: (t: string | null) => (t ? dayjs(t).format("YYYY-MM-DD HH:mm") : "–") },
        ]}
      />
    </Card>
  );
}

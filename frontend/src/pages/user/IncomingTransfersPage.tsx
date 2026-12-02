import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { App, Button, Empty, Popconfirm, Space, Table, Tag, Typography } from "antd";
import dayjs from "dayjs";
import { Link } from "react-router-dom";

import { Transfer, transferApi } from "../../api/workflow";
import { SPECIES } from "../../lib/labels";
import { useApiError } from "../../lib/useApiError";

export const TRANSFER_STATUS: Record<string, { text: string; color: string }> = {
  PENDING: { text: "待確認", color: "orange" },
  ACCEPTED: { text: "已接受", color: "green" },
  REJECTED: { text: "已拒絕", color: "default" },
  CANCELLED: { text: "已取消", color: "default" },
};

/** 領養人收到的寵物檔案移轉。接受後，寵物檔案與收容期間的紀錄即轉到自己名下。 */
export function IncomingTransfersPage() {
  const queryClient = useQueryClient();
  const { message } = App.useApp();
  const onError = useApiError();
  const transfers = useQuery({ queryKey: ["transfers-incoming"], queryFn: transferApi.incoming, refetchInterval: 15_000 });
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["transfers-incoming"] });
    void queryClient.invalidateQueries({ queryKey: ["pets"] });
  };
  const accept = useMutation({
    mutationFn: transferApi.accept,
    onSuccess: (t) => { message.success(`已接收 ${t.pet_name} 的檔案`); refresh(); },
    onError,
  });
  const reject = useMutation({ mutationFn: transferApi.reject, onSuccess: refresh, onError });

  return (
    <>
      <Typography.Title level={3}>領養移轉</Typography.Title>
      <Typography.Paragraph type="secondary">
        合作收容所在你完成領養後，會把寵物的平台檔案移轉給你。接受後即可延續牠在收容期間的健康與飲食紀錄。
      </Typography.Paragraph>
      <Table<Transfer>
        rowKey="transfer_id"
        loading={transfers.isLoading}
        dataSource={transfers.data}
        pagination={{ pageSize: 10, hideOnSinglePage: true }}
        locale={{ emptyText: <Empty description="目前沒有移轉" /> }}
        columns={[
          { title: "寵物", render: (_, t) => (t.status === "ACCEPTED" ? <Link to={`/pets/${t.pet_id}`}>{t.pet_name}</Link> : t.pet_name) },
          { title: "物種／品種", render: (_, t) => `${SPECIES[t.species]}・${t.breed_name}` },
          { title: "收容所", dataIndex: "shelter_name" },
          { title: "發起員工", dataIndex: "staff_name" },
          { title: "發起時間", dataIndex: "created_at", render: (t: string) => dayjs(t).format("YYYY-MM-DD HH:mm") },
          { title: "狀態", dataIndex: "status", render: (s: string) => <Tag color={TRANSFER_STATUS[s].color}>{TRANSFER_STATUS[s].text}</Tag> },
          { title: "", render: (_, t) => t.status === "PENDING" && (
            <Space>
              <Button type="primary" size="small" loading={accept.isPending} onClick={() => accept.mutate(t.transfer_id)}>接受</Button>
              <Popconfirm title="確定要拒絕這筆移轉嗎？" okText="拒絕" cancelText="取消" onConfirm={() => reject.mutate(t.transfer_id)}>
                <Button size="small">拒絕</Button>
              </Popconfirm>
            </Space>
          ) },
        ]}
      />
    </>
  );
}

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { App, Avatar, Button, Checkbox, Empty, Input, Popconfirm, Select, Space, Table, Tag, Typography } from "antd";
import dayjs from "dayjs";
import { useState } from "react";
import { Link } from "react-router-dom";

import { ShelterAnimal, staffApi, Transfer } from "../../api/workflow";
import { ANIMAL_AGE, BODYTYPE, SEX } from "../../lib/labels";
import { useApiError } from "../../lib/useApiError";
import { TRANSFER_STATUS } from "../user/IncomingTransfersPage";

/** 本所公告中的政府資料動物；尚未建檔的可以一鍵建立平台寵物檔案。 */
export function StaffAnimalsPage() {
  const queryClient = useQueryClient();
  const { message } = App.useApp();
  const onError = useApiError();
  const [page, setPage] = useState(1);
  const [onlyUnfiled, setOnlyUnfiled] = useState(false);
  const [q, setQ] = useState("");
  const animals = useQuery({
    queryKey: ["staff-animals", page, onlyUnfiled, q],
    queryFn: () => staffApi.animals({ page, page_size: 20, only_unfiled: onlyUnfiled || undefined, q }),
    placeholderData: keepPreviousData,
  });
  const file = useMutation({
    mutationFn: (a: ShelterAnimal) => staffApi.fileAnimal({ animal_id: a.animal_id }),
    onSuccess: (pet) => {
      message.success(`已建立寵物檔案「${pet.pet_name}」，可以開始記錄體重與飲食`);
      void queryClient.invalidateQueries({ queryKey: ["staff-animals"] });
      void queryClient.invalidateQueries({ queryKey: ["pets"] });
    },
    onError,
  });

  return (
    <>
      <Typography.Title level={3}>本所動物</Typography.Title>
      <Typography.Paragraph type="secondary">
        來自政府「動物認領養」資料的本所公告中動物。建立平台檔案後，才能記錄健康與飲食、取得飼料推薦，並在送養時移轉給領養人。
      </Typography.Paragraph>
      <Space style={{ marginBottom: 16 }} wrap>
        <Input.Search placeholder="收容編號或品種" allowClear style={{ width: 240 }} onSearch={(v) => { setQ(v.trim()); setPage(1); }} />
        <Checkbox checked={onlyUnfiled} onChange={(e) => { setOnlyUnfiled(e.target.checked); setPage(1); }}>只看尚未建檔</Checkbox>
      </Space>
      <Table<ShelterAnimal>
        rowKey="animal_id"
        loading={animals.isFetching}
        dataSource={animals.data?.items}
        locale={{ emptyText: <Empty description="沒有符合的動物" /> }}
        pagination={{ current: page, pageSize: 20, total: animals.data?.total, onChange: setPage, showSizeChanger: false, hideOnSinglePage: true }}
        columns={[
          { title: "", width: 56, render: (_, a) => <Avatar shape="square" size={40} src={a.album_file ?? undefined}>{a.kind}</Avatar> },
          { title: "收容編號", dataIndex: "animal_subid", render: (v, a) => <Link to={`/animals/${a.animal_id}`}>{v}</Link> },
          { title: "類型", dataIndex: "kind" },
          { title: "品種", dataIndex: "variety" },
          { title: "性別", dataIndex: "sex", render: (s: string) => SEX[s] },
          { title: "體型", dataIndex: "bodytype", render: (s: string) => BODYTYPE[s] },
          { title: "年齡", dataIndex: "age", render: (s: string | null) => (s ? ANIMAL_AGE[s] : "未知") },
          { title: "開放認養日", dataIndex: "open_date" },
          { title: "平台檔案", render: (_, a) =>
            a.pet_id ? <Link to={`/staff/pets/${a.pet_id}`}>{a.pet_name}</Link>
            : a.kind === "狗" || a.kind === "貓"
              ? <Button size="small" type="primary" loading={file.isPending && file.variables?.animal_id === a.animal_id} onClick={() => file.mutate(a)}>建立檔案</Button>
              : <Typography.Text type="secondary">僅支援犬貓</Typography.Text> },
        ]}
      />
    </>
  );
}

/** 本所發起的送養移轉；待確認的可以取消。 */
export function StaffTransfersPage() {
  const queryClient = useQueryClient();
  const onError = useApiError();
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState<string>();
  const transfers = useQuery({
    queryKey: ["staff-transfers", page, status],
    queryFn: () => staffApi.transfers({ page, page_size: 20, status }),
    placeholderData: keepPreviousData,
    refetchInterval: 15_000,
  });
  const cancel = useMutation({
    mutationFn: staffApi.cancelTransfer,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["staff-transfers"] }),
    onError,
  });
  return (
    <>
      <Typography.Title level={3}>送養移轉</Typography.Title>
      <Typography.Paragraph type="secondary">在「寵物檔案」中打開寵物，按「發起送養移轉」並輸入領養人的註冊信箱。</Typography.Paragraph>
      <Select allowClear placeholder="全部狀態" style={{ width: 140, marginBottom: 16 }} value={status}
        onChange={(v) => { setStatus(v); setPage(1); }}
        options={Object.entries(TRANSFER_STATUS).map(([value, s]) => ({ value, label: s.text }))} />
      <Table<Transfer>
        rowKey="transfer_id"
        loading={transfers.isFetching}
        dataSource={transfers.data?.items}
        locale={{ emptyText: <Empty description="沒有移轉紀錄" /> }}
        pagination={{ current: page, pageSize: 20, total: transfers.data?.total, onChange: setPage, showSizeChanger: false, hideOnSinglePage: true }}
        columns={[
          { title: "寵物", render: (_, t) => (t.status === "ACCEPTED" ? t.pet_name : <Link to={`/staff/pets/${t.pet_id}`}>{t.pet_name}</Link>) },
          { title: "領養人", render: (_, t) => `${t.adopter_name}（${t.adopter_email}）` },
          { title: "發起員工", dataIndex: "staff_name" },
          { title: "發起時間", dataIndex: "created_at", render: (t: string) => dayjs(t).format("YYYY-MM-DD HH:mm") },
          { title: "回覆時間", dataIndex: "responded_at", render: (t: string | null) => (t ? dayjs(t).format("YYYY-MM-DD HH:mm") : "–") },
          { title: "狀態", dataIndex: "status", render: (s: string) => <Tag color={TRANSFER_STATUS[s].color}>{TRANSFER_STATUS[s].text}</Tag> },
          { title: "", render: (_, t) => t.status === "PENDING" && (
            <Popconfirm title="確定要取消這筆移轉嗎？" okText="取消移轉" cancelText="保留" onConfirm={() => cancel.mutate(t.transfer_id)}>
              <Button size="small" danger>取消</Button>
            </Popconfirm>
          ) },
        ]}
      />
    </>
  );
}

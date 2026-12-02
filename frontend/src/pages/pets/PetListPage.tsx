import { PlusOutlined } from "@ant-design/icons";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Alert, Button, Empty, Input, Space, Table, Tag, Typography } from "antd";
import { useState } from "react";
import { Link } from "react-router-dom";

import { ApiError } from "../../api/client";
import { Pet, petApi } from "../../api/workflow";
import { PetFormModal } from "../../components/PetFormModal";
import { ACTIVITY, SEX, SPECIES, TFN } from "../../lib/labels";

export function formatAge(months: number) {
  if (months < 12) return `${months} 個月`;
  const years = Math.floor(months / 12);
  return months % 12 === 0 ? `${years} 歲` : `${years} 歲 ${months % 12} 個月`;
}

/** USER 看到自己的寵物；STAFF 看到所屬收容所照顧中的寵物（同一支 API，後端依角色回應）。 */
export function PetListPage({ basePath, title }: { basePath: string; title: string }) {
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [creating, setCreating] = useState(false);
  const pets = useQuery({
    queryKey: ["pets", page, q],
    queryFn: () => petApi.list({ page, page_size: 20, q }),
    placeholderData: keepPreviousData,
  });

  return (
    <>
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 16 }} wrap>
        <Typography.Title level={3} style={{ margin: 0 }}>{title}</Typography.Title>
        <Space>
          {basePath.startsWith("/staff") && (
            <Input.Search placeholder="搜尋名字" allowClear style={{ width: 200 }}
              onSearch={(v) => { setQ(v.trim()); setPage(1); }} />
          )}
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreating(true)}>新增寵物</Button>
        </Space>
      </Space>
      {pets.error && <Alert type="error" showIcon message={(pets.error as ApiError).message} style={{ marginBottom: 16 }} />}
      <Table<Pet>
        rowKey="pet_id"
        loading={pets.isFetching}
        dataSource={pets.data?.items}
        locale={{ emptyText: <Empty description="還沒有寵物檔案" /> }}
        pagination={{ current: page, pageSize: 20, total: pets.data?.total, onChange: setPage, hideOnSinglePage: true, showSizeChanger: false }}
        columns={[
          { title: "名字", dataIndex: "pet_name", render: (name, p) => <Link to={`${basePath}/${p.pet_id}`}>{name}</Link> },
          { title: "物種", dataIndex: "species", render: (s: string) => SPECIES[s] },
          { title: "品種", dataIndex: "breed_name" },
          { title: "性別", dataIndex: "sex", render: (s: string) => SEX[s] },
          { title: "年齡", dataIndex: "age_months", render: (m: number, p) => formatAge(m) + (p.birth_estimated ? "（估）" : "") },
          { title: "絕育", dataIndex: "neutered", render: (s: string) => TFN[s] },
          { title: "活動量", dataIndex: "activity_level", render: (s: string) => ACTIVITY[s] },
          { title: "最新體重", dataIndex: "latest_weight_kg", render: (w: number | null) => (w === null ? <Typography.Text type="secondary">尚未記錄</Typography.Text> : `${w} kg`) },
          { title: "狀態", dataIndex: "status", render: (s: string) => (s === "DECEASED" ? <Tag>已過世</Tag> : <Tag color="green">正常</Tag>) },
        ]}
      />
      <PetFormModal open={creating} onClose={() => setCreating(false)} />
    </>
  );
}

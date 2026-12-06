import { useQuery } from "@tanstack/react-query";
import { Alert, Card, Col, Descriptions, Empty, Menu, Result, Row, Space, Spin, Table, Tag, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";
import dayjs from "dayjs";
import { useState } from "react";

import { api } from "../../api/client";
import { CATEGORY, CONDITION_CATEGORY, SPECIES } from "../../lib/labels";

// ---------------------------------------------------------------- API

interface StatMeta {
  name: string;
  title: string;
  purpose: string;
  decision: string;
  technique: string;
  limits: string;
  source: string;
}

interface StatResult extends StatMeta {
  columns: { key: string; title: string }[];
  rows: Record<string, unknown>[];
  elapsed_ms: number;
  generated_at: string;
  synthetic_data: boolean;
}

const statsApi = {
  list: () => api.get<StatMeta[]>("/admin/stats").then((r) => r.data),
  run: (name: string) => api.get<StatResult>(`/admin/stats/${name}`).then((r) => r.data),
};

// ---------------------------------------------------------------- 顯示

const NUMERIC = /^-?\d+(\.\d+)?$/;
const WEEKDAYS = ["週一", "週二", "週三", "週四", "週五", "週六", "週日"];

function display(key: string, value: unknown) {
  if (value === null || value === undefined) return <Typography.Text type="secondary">—</Typography.Text>;
  if (key === "vet_referral" && typeof value === "boolean") return value ? <Tag color="red">需轉介獸醫</Tag> : "否";
  if (typeof value === "boolean") return value ? "是" : "否";
  if (key === "species") return SPECIES[value as string] ?? String(value);
  if (key === "category") return CATEGORY[value as string] ?? CONDITION_CATEGORY[value as string] ?? String(value);
  if (key === "last_seen") return dayjs(value as string).format("YYYY-MM-DD HH:mm");
  return String(value);
}

function heatColor(value: number, max: number) {
  const ratio = max ? value / max : 0;
  return `rgba(22, 119, 255, ${(0.08 + ratio * 0.72).toFixed(2)})`;
}

function buildColumns(result: StatResult): ColumnsType<Record<string, unknown>> {
  const heat = result.name === "m3_usage_by_hour";
  const max = heat
    ? Math.max(...result.rows.flatMap((r) => WEEKDAYS.map((d) => Number(r[d] ?? 0))))
    : 0;
  return result.columns.map((c) => {
    const sample = result.rows.find((r) => r[c.key] !== null && r[c.key] !== undefined)?.[c.key];
    const numeric = typeof sample === "number" || (typeof sample === "string" && NUMERIC.test(sample));
    return {
      key: c.key,
      dataIndex: c.key,
      title: c.title,
      align: numeric ? "right" : "left",
      sorter: numeric
        ? (a, b) => Number(a[c.key] ?? -Infinity) - Number(b[c.key] ?? -Infinity)
        : undefined,
      onCell: heat && WEEKDAYS.includes(c.key)
        ? (row) => ({ style: { background: heatColor(Number(row[c.key] ?? 0), max) } })
        : undefined,
      render: (value: unknown) => display(c.key, value),
    };
  });
}

function StatView({ name }: { name: string }) {
  const q = useQuery({
    queryKey: ["admin-stat", name],
    queryFn: () => statsApi.run(name),
    staleTime: 60_000,
    retry: false,
  });
  if (q.isLoading) return <Spin style={{ display: "block", margin: 48 }} />;
  if (q.isError || !q.data) {
    const message = (q.error as { response?: { data?: { error?: { message?: string } } } })?.response?.data?.error?.message;
    return <Result status="warning" title="無法取得統計結果" subTitle={message ?? "請稍後再試"} />;
  }
  const r = q.data;
  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <div>
        <Typography.Title level={4} style={{ marginBottom: 4 }}>{r.title}</Typography.Title>
        <Space size="small" wrap>
          <Tag color={r.source.includes("Mongo") ? "green" : "blue"}>{r.source}</Tag>
          <Typography.Text type="secondary">
            執行 {r.elapsed_ms} 毫秒 · {dayjs(r.generated_at).format("YYYY-MM-DD HH:mm:ss")}
          </Typography.Text>
        </Space>
      </div>
      {r.synthetic_data && (
        <Alert
          type="warning"
          showIcon
          message="此資料庫含合成資料"
          description="帳號、寵物、紀錄、回饋與行為事件中有程式產生的合成資料（壓力測試用），以下數字只用來示範分析方法，不代表真實使用情形。產品與收容所為真實資料。"
        />
      )}
      <Descriptions column={1} size="small" bordered styles={{ label: { width: 120 } }}>
        <Descriptions.Item label="目的">{r.purpose}</Descriptions.Item>
        <Descriptions.Item label="支援的決策">{r.decision}</Descriptions.Item>
        <Descriptions.Item label="資料庫技巧">{r.technique}</Descriptions.Item>
        <Descriptions.Item label="限制">{r.limits}</Descriptions.Item>
      </Descriptions>
      <Table
        size="small"
        rowKey="__row"
        columns={buildColumns(r)}
        dataSource={r.rows.map((row, i) => ({ ...row, __row: i }))}
        pagination={r.rows.length > 25 ? { pageSize: 25, showSizeChanger: false } : false}
        scroll={{ x: "max-content" }}
        locale={{ emptyText: <Empty description="沒有符合條件的資料" /> }}
      />
      <Typography.Text type="secondary">
        只顯示彙總數字，不含個別寵物或飼主資料。SQL 與 MongoDB pipeline 原文在專案的 db/analysis/{r.name}。
      </Typography.Text>
    </Space>
  );
}

export function AdminStatsPage() {
  const list = useQuery({ queryKey: ["admin-stats"], queryFn: statsApi.list });
  const [selected, setSelected] = useState<string>();
  const current = selected ?? list.data?.[0]?.name;

  return (
    <Row gutter={16}>
      <Col xs={24} lg={7} xl={6}>
        <Card title="統計項目" size="small" styles={{ body: { padding: 0 } }} loading={list.isLoading}>
          <Menu
            mode="inline"
            selectedKeys={current ? [current] : []}
            onClick={(e) => setSelected(e.key)}
            items={(list.data ?? []).map((s) => ({
              key: s.name,
              label: <span title={s.title}>{s.title}</span>,
            }))}
            style={{ borderInlineEnd: "none" }}
          />
        </Card>
      </Col>
      <Col xs={24} lg={17} xl={18}>
        <Card>{current ? <StatView key={current} name={current} /> : <Empty />}</Card>
      </Col>
    </Row>
  );
}

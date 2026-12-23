import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert, App, Breadcrumb, Button, Card, Col, Empty, Form, InputNumber, Result, Row, Skeleton, Space, Statistic, Table, Tag, Typography,
} from "antd";
import dayjs from "dayjs";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ApiError } from "../api/client";
import { GroupSummary, summaryApi, SummaryListItem, SummaryPet, SummaryProduct } from "../api/workflow";
import { useAuth } from "../auth/AuthContext";
import { ATTRIBUTION, DISCLAIMER, formatPrice, OUTCOME, SPECIES } from "../lib/labels";
import { useApiError } from "../lib/useApiError";

/** 收容所員工看到「收容所飼料總結」，飼主看到「家戶飼料總結」。同一組頁面，後端依角色決定範圍。 */
function useScope() {
  const { account } = useAuth();
  const staff = account?.role === "STAFF";
  return {
    title: staff ? "收容所飼料總結" : "家戶飼料總結",
    basePath: staff ? "/staff/summaries" : "/summaries",
    petPath: staff ? "/staff/pets" : "/pets",
    who: staff ? `${account?.shelter_name ?? "本收容所"}目前照顧中的所有動物` : "你名下的所有寵物",
  };
}

const kg = (grams: number) => (grams >= 1000 ? `${(grams / 1000).toLocaleString("zh-TW", { maximumFractionDigits: 1 })} 公斤` : `${grams} 公克`);

export function SummaryListPage() {
  const scope = useScope();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { message } = App.useApp();
  const onError = useApiError();
  const list = useQuery({ queryKey: ["summaries"], queryFn: summaryApi.list });
  const create = useMutation({
    mutationFn: (v: { budget?: number }) => summaryApi.create(v.budget ?? undefined),
    onSuccess: (s) => {
      void queryClient.invalidateQueries({ queryKey: ["summaries"] });
      if (s.reused_recommendations) message.info(`沿用了 ${s.reused_recommendations} 筆 24 小時內條件相同的推薦`);
      navigate(`${scope.basePath}/${s.summary_id}`);
    },
    onError,
  });

  return (
    <>
      <Typography.Title level={3}>{scope.title}</Typography.Title>
      <Card style={{ marginBottom: 16 }}>
        <Typography.Paragraph>
          一次為{scope.who}產生飼料總結：每隻的建議產品與每日份量、各產品的合計用量與參考花費、需轉介獸醫或待補資料的名單，
          以及 AI 撰寫的重點摘要。系統會盡量用最少種類的產品涵蓋所有寵物，方便統一規劃。
        </Typography.Paragraph>
        <Form layout="inline" onFinish={create.mutate} style={{ rowGap: 8 }}>
          <Form.Item name="budget" label="整體每月預算（選填）"><InputNumber min={1} step={1000} suffix="元" style={{ width: 160 }} /></Form.Item>
          <Button type="primary" htmlType="submit" loading={create.isPending}>產生總結</Button>
        </Form>
        {create.isPending && <Typography.Text type="secondary">正在逐隻計算推薦，動物較多時需要一點時間…</Typography.Text>}
      </Card>
      <Table<SummaryListItem>
        rowKey="summary_id"
        title={() => "歷次總結"}
        loading={list.isLoading}
        dataSource={list.data}
        pagination={{ pageSize: 10, hideOnSinglePage: true }}
        locale={{ emptyText: <Empty description="還沒有產生過總結" /> }}
        columns={[
          { title: "產生時間", dataIndex: "created_at", render: (t: string, s) => <Link to={`${scope.basePath}/${s.summary_id}`}>{dayjs(t).format("YYYY-MM-DD HH:mm")}</Link> },
          { title: "寵物數", dataIndex: "pet_count" },
          { title: "有推薦", dataIndex: "ok_count" },
          { title: "轉介獸醫", dataIndex: "vet_referral_count" },
          { title: "待補資料", dataIndex: "pending_count" },
          { title: "使用產品數", dataIndex: "product_count" },
          { title: "預算", dataIndex: "budget", render: (b: number | null) => (b ? formatPrice(b) : "不限") },
          { title: "產生者", dataIndex: "requested_by_name" },
        ]}
      />
    </>
  );
}

export function SummaryDetailPage() {
  const scope = useScope();
  const id = Number(useParams().id);
  const { data: s, error, isLoading } = useQuery({ queryKey: ["summary", id], queryFn: () => summaryApi.get(id), retry: false });
  if ((error as ApiError | null)?.status === 404) {
    return <Result status="404" title="找不到這份總結" extra={<Link to={scope.basePath}>回到{scope.title}</Link>} />;
  }
  if (error) return <Alert type="error" showIcon message={(error as ApiError).message} />;
  if (isLoading || !s) return <Skeleton active paragraph={{ rows: 10 }} />;
  return <SummaryView s={s} scope={scope} />;
}

function SummaryView({ s, scope }: { s: GroupSummary; scope: ReturnType<typeof useScope> }) {
  const attention = [
    ...s.attention.vet_referral.map((n) => ({ name: n, kind: "VET_REFERRAL", text: "有需獸醫處理的狀況，未推薦飼料，請安排獸醫諮詢" })),
    ...s.attention.no_match.map((n) => ({ name: n, kind: "NO_MATCH", text: "沒有符合條件的產品" })),
    ...s.attention.pending.map((n) => ({ name: n, kind: "PENDING", text: "缺少體重紀錄（未滿一歲的犬另需成年後體型），未產生推薦" })),
  ];
  return (
    <>
      <Breadcrumb style={{ marginBottom: 16 }}
        items={[{ title: <Link to={scope.basePath}>{scope.title}</Link> }, { title: dayjs(s.created_at).format("YYYY-MM-DD HH:mm") }]} />
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 12 }} wrap>
        <Typography.Title level={3} style={{ margin: 0 }}>{s.scope === "SHELTER" ? `${s.shelter_name}飼料總結` : "家戶飼料總結"}</Typography.Title>
        <Typography.Text type="secondary">{s.requested_by_name} 產生・{s.model_version}</Typography.Text>
      </Space>
      <Alert type="info" showIcon style={{ marginBottom: 16 }} message={s.disclaimer || DISCLAIMER} />

      <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
        <Col xs={12} md={4}><Card size="small"><Statistic title="寵物數" value={s.pet_count} /></Card></Col>
        <Col xs={12} md={4}><Card size="small"><Statistic title="有推薦" value={s.ok} valueStyle={{ color: "#389e0d" }} /></Card></Col>
        <Col xs={12} md={4}><Card size="small"><Statistic title="轉介獸醫" value={s.vet_referral} valueStyle={{ color: s.vet_referral ? "#cf1322" : undefined }} /></Card></Col>
        <Col xs={12} md={4}><Card size="small"><Statistic title="待補資料" value={s.pending} /></Card></Col>
        <Col xs={12} md={4}><Card size="small"><Statistic title="使用產品" value={s.products.length} suffix="種" /></Card></Col>
        <Col xs={12} md={4}><Card size="small">
          <Statistic title={s.price_partial ? "每月參考花費（部分）" : "每月參考花費"} value={s.monthly_cost ?? "—"}
            prefix={s.monthly_cost !== null ? "NT$" : undefined} />
        </Card></Col>
      </Row>

      {s.over_budget > 0 && (
        <Alert type="warning" showIcon style={{ marginBottom: 16 }}
          message={`超出整體每月預算（${formatPrice(s.budget)}）約 ${formatPrice(s.over_budget)}`}
          description="系統不會自動替換產品。下方「每隻寵物」表格列出各自前 3 名中費用較低的選項，可自行評估。" />
      )}

      <Card title="AI 重點摘要" size="small" style={{ marginBottom: 16 }}>
        <Typography.Paragraph style={{ whiteSpace: "pre-line", marginBottom: 0 }}>{s.summary_text}</Typography.Paragraph>
      </Card>

      <Card title="產品用量" size="small" style={{ marginBottom: 16 }}>
        <Table<SummaryProduct>
          size="small" rowKey="product_id" pagination={false} dataSource={s.products}
          locale={{ emptyText: "沒有任何寵物取得推薦" }}
          columns={[
            { title: "產品", dataIndex: "product_name", render: (n: string, p) => <Link to={`/products/${p.product_id}`}>{n}</Link> },
            { title: "物種", dataIndex: "species", render: (sp: string) => SPECIES[sp] },
            { title: "涵蓋寵物", dataIndex: "pet_count", align: "right" },
            { title: "每日合計", dataIndex: "daily_grams", align: "right", render: kg },
            { title: "30 天用量", dataIndex: "grams_30_days", align: "right", render: kg },
            { title: "每月參考花費", dataIndex: "monthly_cost", align: "right", render: (c: number | null) => (c === null ? "價格未知" : formatPrice(c)) },
          ]}
        />
        {s.unknown_price_products > 0 && (
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {s.unknown_price_products} 種產品價格未知，未計入合計。{s.price_note}
          </Typography.Text>
        )}
      </Card>

      {attention.length > 0 && (
        <Card title="需注意" size="small" style={{ marginBottom: 16 }}>
          <Table size="small" rowKey={(r) => r.kind + r.name} pagination={false} dataSource={attention}
            columns={[
              { title: "寵物", dataIndex: "name" },
              { title: "狀態", dataIndex: "kind", render: (k: string) => <Tag color={OUTCOME[k].color}>{OUTCOME[k].text}</Tag> },
              { title: "說明", dataIndex: "text" },
            ]} />
        </Card>
      )}

      <Card title="每隻寵物" size="small" style={{ marginBottom: 16 }}>
        <Table<SummaryPet>
          size="small" rowKey="pet_id" dataSource={s.pets} pagination={{ pageSize: 20, hideOnSinglePage: true }}
          expandable={{
            rowExpandable: (p) => p.warnings.length > 0 || p.cheaper_options.length > 0,
            expandedRowRender: (p) => (
              <Space direction="vertical">
                {p.warnings.map((w) => <Typography.Text key={w} type="warning">・{w}</Typography.Text>)}
                {p.cheaper_options.map((o) => (
                  <Typography.Text key={o.product_id}>較低價選項：{o.product_name}，每日 {o.daily_grams} g，每月約 {formatPrice(o.monthly_cost)}（省 {formatPrice(o.saving)}）</Typography.Text>
                ))}
              </Space>
            ),
          }}
          columns={[
            { title: "寵物", dataIndex: "pet_name", render: (n: string, p) => <Link to={`${scope.petPath}/${p.pet_id}`}>{n}</Link> },
            { title: "物種", dataIndex: "species", render: (sp: string) => SPECIES[sp] },
            { title: "結果", dataIndex: "status", render: (st: string) => <Tag color={OUTCOME[st].color}>{OUTCOME[st].text}</Tag> },
            { title: "採用產品", dataIndex: "product_name", render: (n: string | null) => n ?? "–" },
            { title: "每日份量", dataIndex: "daily_grams", align: "right", render: (g: number | null) => (g ? `${g} g` : "–") },
            { title: "每月花費", dataIndex: "monthly_cost", align: "right", render: (c: number | null, p) => (p.product_id ? formatPrice(c) : "–") },
            { title: "推薦時間", dataIndex: "rec_time", render: (t: string | null) => (t ? dayjs(t).format("MM-DD HH:mm") : "–") },
          ]}
        />
      </Card>
      <Typography.Paragraph type="secondary" style={{ fontSize: 12 }}>
        總結只反映產生當下的狀況，寵物資料更新後請重新產生。價格為參考價，本系統不提供訂購。{s.attribution || ATTRIBUTION}
      </Typography.Paragraph>
    </>
  );
}

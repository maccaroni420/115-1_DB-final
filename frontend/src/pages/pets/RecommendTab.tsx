import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert, Button, Card, Descriptions, Empty, Form, InputNumber, List, Modal, Select, Space, Table, Tag, Tooltip, Typography,
} from "antd";
import dayjs from "dayjs";
import { useState } from "react";
import { Link } from "react-router-dom";

import { Pet, petApi, recApi, Recommendation, RecSummary } from "../../api/workflow";
import {
  ACTIVITY, ADULT_SIZE, ATTRIBUTION, BCS, CATEGORY, DISCLAIMER, formatPrice, OUTCOME, PORTION_BASIS, TFN,
} from "../../lib/labels";
import { track } from "../../lib/track";
import { useApiError } from "../../lib/useApiError";
import { formatAge } from "./PetListPage";

const FIELD_LABEL: Record<string, string> = {
  weight_kg_used: "體重", age_month_used: "月齡", activity_level_used: "活動量", neutered_used: "絕育狀態",
  bcs_used: "體態", adult_size_used: "體型", budget: "每月預算", preferred_category: "偏好種類", outcome: "推薦結果",
};
const EXCLUDED_LABEL: Record<string, string> = {
  size: "體型不符", environment: "室內專用（生活環境不是室內或未填）", allergy: "含過敏原類別成分或沒有成分資料", rule: "為其他需求設計", no_portion: "無法計算份量",
  no_price: "沒有參考價格", over_budget: "超出預算",
};

function Conditions({ rec }: { rec: Recommendation }) {
  return (
    <Descriptions size="small" column={{ xs: 1, sm: 2, md: 4 }} style={{ marginBottom: 12 }}>
      <Descriptions.Item label="當時體重">{rec.weight_kg_used} kg</Descriptions.Item>
      <Descriptions.Item label="當時年齡">{formatAge(rec.age_month_used)}</Descriptions.Item>
      <Descriptions.Item label="活動量">{ACTIVITY[rec.activity_level_used]}</Descriptions.Item>
      <Descriptions.Item label="絕育">{TFN[rec.neutered_used]}</Descriptions.Item>
      <Descriptions.Item label="體態">{rec.bcs_used ? BCS[rec.bcs_used] : "未評估"}</Descriptions.Item>
      {rec.adult_size_used && <Descriptions.Item label="體型">{ADULT_SIZE[rec.adult_size_used]}</Descriptions.Item>}
      <Descriptions.Item label="每月預算">{rec.budget ? formatPrice(rec.budget) : "不限"}</Descriptions.Item>
      <Descriptions.Item label="偏好種類">{rec.preferred_category ? CATEGORY[rec.preferred_category] : "不限"}</Descriptions.Item>
      <Descriptions.Item label="當時納入考量的狀況" span="filled">
        {rec.conditions.length === 0 ? "無" : rec.conditions.map((c) => (
          <Tag key={c.condition_id} color={c.vet_referral ? "red" : undefined}>{c.condition_name}</Tag>
        ))}
      </Descriptions.Item>
    </Descriptions>
  );
}

function Result({ rec }: { rec: Recommendation }) {
  const outcome = OUTCOME[rec.outcome];
  const excluded = Object.entries(rec.excluded ?? {}).filter(([, n]) => n > 0);
  return (
    <Card size="small"
      title={<Space>推薦結果・{dayjs(rec.rec_time).format("YYYY-MM-DD HH:mm")}<Tag color={outcome.color}>{outcome.text}</Tag></Space>}
      extra={<Typography.Text type="secondary">由{rec.requested_by_role === "STAFF" ? "收容所" : "飼主"} {rec.requested_by_name} 發起・{rec.model_version}</Typography.Text>}>
      <Conditions rec={rec} />
      {rec.outcome === "VET_REFERRAL" && (
        <Alert type="error" showIcon style={{ marginBottom: 12 }} message="需轉介獸醫"
          description="這隻寵物有需要獸醫處理的健康狀況，系統不推薦任何飼料。飲食請依獸醫師的建議安排。" />
      )}
      {rec.outcome === "NO_MATCH" && (
        <Alert type="warning" showIcon style={{ marginBottom: 12 }} message="沒有符合條件的產品"
          description="可以放寬每月預算或種類偏好後再試一次。" />
      )}
      {rec.warnings.length > 0 && (
        <Alert type="warning" showIcon style={{ marginBottom: 12 }} message="提示"
          description={<ul style={{ margin: 0, paddingLeft: 20 }}>{rec.warnings.map((w) => <li key={w}>{w}</li>)}</ul>} />
      )}
      <Alert type="info" showIcon style={{ marginBottom: 12 }} message={rec.disclaimer || DISCLAIMER} />
      {rec.items.length > 0 && (
        <List
          dataSource={rec.items}
          renderItem={(item) => (
            <List.Item>
              <List.Item.Meta
                avatar={<Tag color="red" style={{ fontSize: 16, padding: "4px 10px" }}>{item.rank_no}</Tag>}
                title={
                  <Space wrap>
                    <Link to={`/products/${item.product_id}`}
                      onClick={() => track("rec_item_click", { rec_id: rec.rec_id, product_id: item.product_id, rank_no: item.rank_no, pet_id: rec.pet_id })}>
                      {item.product_name}
                    </Link>
                    <Tag title="觸發的規則">規則 {item.rule_code}</Tag>
                  </Space>
                }
                description={
                  <>
                    {item.reason}
                    <div style={{ fontSize: 12, marginTop: 4 }}>
                      份量與費用為估算，僅供參考，請依寵物實際體態調整並諮詢獸醫師。
                      {item.source_url && <> <a href={item.source_url} target="_blank" rel="noreferrer">官網產品頁</a></>}
                    </div>
                  </>
                }
              />
              <Space direction="vertical" size={0} style={{ textAlign: "right", minWidth: 130 }}>
                <Typography.Text strong>
                  每日 {item.daily_grams} g{item.portion_basis === "FORMULA" && <Typography.Text type="warning">（暫定）</Typography.Text>}
                </Typography.Text>
                <Tooltip title={PORTION_BASIS[item.portion_basis]?.tip}>
                  <Tag color={PORTION_BASIS[item.portion_basis]?.color}>{PORTION_BASIS[item.portion_basis]?.text ?? item.portion_basis}</Tag>
                </Tooltip>
                <Typography.Text type="secondary">{item.monthly_cost !== null ? `每月約 ${formatPrice(item.monthly_cost)}` : "價格未提供"}</Typography.Text>
                <Tag>{CATEGORY[item.category]}</Tag>
              </Space>
            </List.Item>
          )}
        />
      )}
      {excluded.length > 0 && (
        <Typography.Paragraph type="secondary" style={{ fontSize: 12, marginTop: 8 }}>
          未列入推薦的產品：{excluded.map(([k, n]) => `${EXCLUDED_LABEL[k] ?? k} ${n} 項`).join("、")}。
        </Typography.Paragraph>
      )}
      <Typography.Paragraph type="secondary" style={{ fontSize: 12, marginBottom: 0 }}>
        排名是可替換的選項，不是搭配比例；每項各自列出建議每日份量。{rec.attribution || ATTRIBUTION}
      </Typography.Paragraph>
    </Card>
  );
}

function CompareModal({ ids, onClose }: { ids: [number, number]; onClose: () => void }) {
  const cmp = useQuery({ queryKey: ["rec-compare", ids], queryFn: () => recApi.compare(ids[0], ids[1]) });
  const d = cmp.data;
  return (
    <Modal open title="比較兩次推薦" width={760} footer={null} onCancel={onClose}>
      {d && (
        <>
          <Alert type="info" showIcon style={{ marginBottom: 12 }} message={DISCLAIMER} />
          <Typography.Paragraph>
            {dayjs(d.a.rec_time).format("YYYY-MM-DD HH:mm")}（舊） → {dayjs(d.b.rec_time).format("YYYY-MM-DD HH:mm")}（新）
          </Typography.Paragraph>
          <Typography.Paragraph>
            條件變化：
            {d.changed_fields.length + d.conditions_added.length + d.conditions_removed.length === 0 && "兩次使用的條件相同"}
            {d.changed_fields.map((f) => <Tag key={f} color="blue">{FIELD_LABEL[f]}改變</Tag>)}
            {d.conditions_added.map((c) => <Tag key={c} color="orange">新增：{c}</Tag>)}
            {d.conditions_removed.map((c) => <Tag key={c}>已改善：{c}</Tag>)}
          </Typography.Paragraph>
          <Table size="small" pagination={false} rowKey="product_id" dataSource={d.products}
            columns={[
              { title: "產品", dataIndex: "product_name" },
              { title: "舊名次", dataIndex: "rank_a", render: (v: number | null) => v ?? "–" },
              { title: "新名次", dataIndex: "rank_b", render: (v: number | null) => v ?? "–" },
              { title: "舊份量", dataIndex: "daily_grams_a", render: (v: number | null) => (v ? `${v} g` : "–") },
              { title: "新份量", dataIndex: "daily_grams_b", render: (v: number | null) => (v ? `${v} g` : "–") },
            ]} />
          <Typography.Paragraph type="secondary" style={{ fontSize: 12, marginTop: 8 }}>{ATTRIBUTION}</Typography.Paragraph>
        </>
      )}
    </Modal>
  );
}

export function RecommendTab({ pet }: { pet: Pet }) {
  const queryClient = useQueryClient();
  const onError = useApiError();
  const [shown, setShown] = useState<Recommendation | null>(null);
  const [selected, setSelected] = useState<number[]>([]);
  const [comparing, setComparing] = useState<[number, number] | null>(null);
  const history = useQuery({ queryKey: ["pet", pet.pet_id, "recommendations"], queryFn: () => petApi.recommendations(pet.pet_id) });
  const run = useMutation({
    mutationFn: (v: { budget?: number; preferred_category?: "DRY" | "WET" | "MILK" }) =>
      petApi.recommend(pet.pet_id, { budget: v.budget ?? undefined, preferred_category: v.preferred_category ?? undefined }),
    onSuccess: (rec) => {
      setShown(rec);
      void queryClient.invalidateQueries({ queryKey: ["pet", pet.pet_id, "recommendations"] });
    },
    onError,
  });
  const open = useMutation({ mutationFn: recApi.get, onSuccess: setShown, onError });
  const needsSize = pet.species === "DOG" && pet.age_months < 12 && !pet.adult_size;
  const missing = [pet.latest_weight_kg === null && "體重紀錄", needsSize && "成年後體型（在「編輯」中填寫）"].filter(Boolean);

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      {missing.length > 0 && <Alert type="warning" showIcon message={`請先補齊：${missing.join("、")}，才能取得推薦。`} />}
      <Form layout="inline" onFinish={run.mutate} style={{ rowGap: 8 }}>
        <Form.Item name="budget" label="每月預算（選填）"><InputNumber min={1} step={100} suffix="元" style={{ width: 140 }} /></Form.Item>
        <Form.Item name="preferred_category" label="偏好種類">
          <Select allowClear placeholder="不限" style={{ width: 110 }} options={Object.entries(CATEGORY).map(([value, label]) => ({ value, label }))} />
        </Form.Item>
        <Button type="primary" htmlType="submit" loading={run.isPending} disabled={missing.length > 0}>取得推薦</Button>
      </Form>
      <Typography.Text type="secondary">
        規則與程式依月齡、體重、體態、體型、活動量、絕育狀態與持續中的健康需求挑選前 3 名產品並計算每日份量；AI 只負責撰寫說明。
        每次推薦都會保存當時的條件，方便日後比較。
      </Typography.Text>
      {shown && <Result rec={shown} />}
      <Card size="small" title="歷史推薦"
        extra={<Button size="small" disabled={selected.length !== 2}
          onClick={() => setComparing([Math.min(...selected), Math.max(...selected)])}>比較勾選的兩次</Button>}>
        <Table<RecSummary>
          size="small"
          rowKey="rec_id"
          loading={history.isLoading}
          dataSource={history.data}
          pagination={{ pageSize: 8, hideOnSinglePage: true }}
          locale={{ emptyText: <Empty description="還沒有推薦紀錄" /> }}
          rowSelection={{ selectedRowKeys: selected, onChange: (keys) => setSelected((keys as number[]).slice(-2)), hideSelectAll: true }}
          columns={[
            { title: "時間", dataIndex: "rec_time", render: (t: string) => dayjs(t).format("YYYY-MM-DD HH:mm") },
            { title: "結果", dataIndex: "outcome", render: (o: string) => <Tag color={OUTCOME[o].color}>{OUTCOME[o].text}</Tag> },
            { title: "體重", dataIndex: "weight_kg_used", render: (w: number) => `${w} kg` },
            { title: "預算", dataIndex: "budget", render: (b: number | null) => (b ? formatPrice(b) : "不限") },
            { title: "第一名", dataIndex: "top_product", render: (p: string | null) => p ?? <Typography.Text type="secondary">–</Typography.Text> },
            { title: "發起人", render: (_, r) => (r.requested_by_role === "STAFF" ? <Tag color="gold">收容所</Tag> : <Tag color="blue">飼主</Tag>) },
            { title: "", render: (_, r) => <Button size="small" onClick={() => open.mutate(r.rec_id)}>查看</Button> },
          ]}
        />
      </Card>
      {comparing && <CompareModal ids={comparing} onClose={() => setComparing(null)} />}
    </Space>
  );
}

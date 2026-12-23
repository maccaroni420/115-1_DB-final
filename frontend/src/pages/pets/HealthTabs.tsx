import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, DatePicker, Empty, Form, Input, InputNumber, Popconfirm, Rate, Select, Space, Table, Tag, Typography } from "antd";
import dayjs from "dayjs";

import { productApi, referenceApi } from "../../api/endpoints";
import type { Species } from "../../api/types";
import { Diet, Feedback, Pet, petApi, PetCondition, PetRecord } from "../../api/workflow";
import { ACTIVITY, ALLERGEN, ATTRIBUTION, BCS, CONDITION_CATEGORY } from "../../lib/labels";
import { useApiError } from "../../lib/useApiError";

const today = () => dayjs().format("YYYY-MM-DD");

/** 紀錄者標籤：飼主接手後仍分辨得出哪些紀錄是收容期間留下的。 */
function Recorder({ name, role }: { name: string; role: string }) {
  return role === "STAFF" ? <Tag color="gold">收容所・{name}</Tag> : <Tag color="blue">飼主・{name}</Tag>;
}

function WeightChart({ records }: { records: PetRecord[] }) {
  const points = records.filter((r) => r.weight_kg !== null).map((r) => ({ t: dayjs(r.recorded_at).valueOf(), w: r.weight_kg as number })).reverse();
  if (points.length < 2) return null;
  const W = 720, H = 180, P = 32;
  const ts = points.map((p) => p.t), ws = points.map((p) => p.w);
  const [t0, t1] = [Math.min(...ts), Math.max(...ts)];
  const [w0, w1] = [Math.min(...ws), Math.max(...ws)];
  const x = (t: number) => P + ((t - t0) / (t1 - t0 || 1)) * (W - 2 * P);
  const y = (w: number) => H - P - ((w - w0) / (w1 - w0 || 1)) * (H - 2 * P);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: W, marginBottom: 16 }} role="img" aria-label="體重變化圖">
      <line x1={P} y1={H - P} x2={W - P} y2={H - P} stroke="#d9d9d9" />
      <polyline fill="none" stroke="#d4380d" strokeWidth={2} points={points.map((p) => `${x(p.t)},${y(p.w)}`).join(" ")} />
      {points.map((p) => (
        <circle key={p.t} cx={x(p.t)} cy={y(p.w)} r={3} fill="#d4380d">
          <title>{`${dayjs(p.t).format("YYYY-MM-DD")}：${p.w} kg`}</title>
        </circle>
      ))}
      <text x={P} y={14} fontSize={12} fill="#8c8c8c">{w1} kg</text>
      <text x={P} y={H - P + 16} fontSize={12} fill="#8c8c8c">{dayjs(t0).format("YYYY-MM-DD")}（{w0 === w1 ? "" : `${w0} kg 起`}）</text>
      <text x={W - P} y={H - P + 16} fontSize={12} fill="#8c8c8c" textAnchor="end">{dayjs(t1).format("YYYY-MM-DD")}</text>
    </svg>
  );
}

// ---------------------------------------------------------------- 體重與觀察

export function RecordsTab({ pet }: { pet: Pet }) {
  const [form] = Form.useForm();
  const queryClient = useQueryClient();
  const onError = useApiError();
  const records = useQuery({ queryKey: ["pet", pet.pet_id, "records"], queryFn: () => petApi.records(pet.pet_id) });
  const add = useMutation({
    mutationFn: (v: Record<string, unknown>) => petApi.addRecord(pet.pet_id, v),
    onSuccess: () => {
      form.resetFields();
      void queryClient.invalidateQueries({ queryKey: ["pet", pet.pet_id] });
      void queryClient.invalidateQueries({ queryKey: ["pets"] });
    },
    onError,
  });
  return (
    <>
      <Form form={form} layout="inline" onFinish={add.mutate} style={{ marginBottom: 16, rowGap: 8 }}>
        <Form.Item name="weight_kg" label="體重"><InputNumber min={0.01} max={999} step={0.1} suffix="kg" /></Form.Item>
        <Form.Item name="bcs" label="體態">
          <Select allowClear style={{ width: 90 }} options={Object.entries(BCS).map(([value, label]) => ({ value, label }))} />
        </Form.Item>
        <Form.Item name="appetite" label="食慾"><Rate /></Form.Item>
        <Form.Item name="stool" label="糞便"><Rate /></Form.Item>
        <Form.Item name="activity" label="當日活動量">
          <Select allowClear style={{ width: 90 }} options={["LOW", "MEDIUM", "HIGH"].map((v) => ({ value: v, label: ACTIVITY[v] }))} />
        </Form.Item>
        <Form.Item name="note"><Input placeholder="觀察備註" maxLength={200} style={{ width: 220 }} /></Form.Item>
        <Button type="primary" htmlType="submit" loading={add.isPending}>新增紀錄</Button>
      </Form>
      <Typography.Paragraph type="secondary">
        每次只需填有量測或觀察到的項目。體態對應官網的略低／理想／略高；食慾與糞便為 1–5 分，5 分最佳。推薦至少需要一筆體重紀錄。
      </Typography.Paragraph>
      <WeightChart records={records.data ?? []} />
      <Table<PetRecord>
        size="small"
        rowKey="recorded_at"
        loading={records.isLoading}
        dataSource={records.data}
        locale={{ emptyText: <Empty description="還沒有紀錄。記錄體重後才能取得飼料推薦。" /> }}
        pagination={{ pageSize: 10, hideOnSinglePage: true }}
        columns={[
          { title: "時間", dataIndex: "recorded_at", render: (t: string) => dayjs(t).format("YYYY-MM-DD HH:mm") },
          { title: "體重", dataIndex: "weight_kg", render: (w: number | null) => (w === null ? "–" : `${w} kg`) },
          { title: "體態", dataIndex: "bcs", render: (v: string | null) => (v ? <Tag color={v === "IDEAL" ? "green" : "orange"}>{BCS[v]}</Tag> : "–") },
          { title: "食慾", dataIndex: "appetite", render: (v: number | null) => v ?? "–" },
          { title: "糞便", dataIndex: "stool", render: (v: number | null) => v ?? "–" },
          { title: "活動量", dataIndex: "activity", render: (v: string | null) => (v ? ACTIVITY[v] : "–") },
          { title: "備註", dataIndex: "note" },
          { title: "紀錄者", render: (_, r) => <Recorder name={r.recorded_by_name} role={r.recorded_by_role} /> },
        ]}
      />
    </>
  );
}

// ---------------------------------------------------------------- 健康狀況與過敏

export function ConditionsTab({ pet }: { pet: Pet }) {
  const [form] = Form.useForm();
  const queryClient = useQueryClient();
  const onError = useApiError();
  const key = ["pet", pet.pet_id, "conditions"];
  const mine = useQuery({ queryKey: key, queryFn: () => petApi.conditions(pet.pet_id) });
  const all = useQuery({ queryKey: ["conditions", "all"], queryFn: () => referenceApi.conditions(), staleTime: Infinity });
  const done = (list: PetCondition[]) => queryClient.setQueryData(key, list);
  const add = useMutation({
    mutationFn: (v: { condition_id: number; note?: string }) => petApi.addCondition(pet.pet_id, v),
    onSuccess: (list) => { form.resetFields(); done(list); },
    onError,
  });
  const toggle = useMutation({
    mutationFn: (c: PetCondition) => petApi.setConditionStatus(pet.pet_id, c.condition_id, c.status === "ACTIVE" ? "RESOLVED" : "ACTIVE"),
    onSuccess: done,
    onError,
  });
  const groups = Object.entries(CONDITION_CATEGORY).map(([category, label]) => ({
    label,
    options: (all.data ?? []).filter((c) => c.category === category).map((c) => ({
      value: c.condition_id, label: c.vet_referral ? `${c.condition_name}（需轉介獸醫）` : c.condition_name })),
  }));
  return (
    <>
      <Form form={form} layout="inline" onFinish={add.mutate} style={{ marginBottom: 16, rowGap: 8 }}>
        <Form.Item name="condition_id" rules={[{ required: true, message: "請選擇" }]}>
          <Select showSearch optionFilterProp="label" placeholder="健康狀況、特殊需求、飲食限制或過敏" style={{ width: 300 }} options={groups} />
        </Form.Item>
        <Form.Item name="note"><Input placeholder="備註（選填）" maxLength={200} style={{ width: 240 }} /></Form.Item>
        <Button type="primary" htmlType="submit" loading={add.isPending}>新增</Button>
      </Form>
      <Typography.Paragraph type="secondary">
        推薦時會優先選擇符合「持續中」需求的飼料，並排除含有過敏原的產品；有「需轉介獸醫」的狀況時不推薦飼料。狀況改善後改為「已改善」即可，紀錄仍會保留。
      </Typography.Paragraph>
      <Table<PetCondition>
        size="small"
        rowKey="condition_id"
        loading={mine.isLoading}
        dataSource={mine.data}
        pagination={false}
        locale={{ emptyText: <Empty description="沒有登記任何狀況" /> }}
        columns={[
          { title: "狀況", dataIndex: "condition_name" },
          { title: "類別", dataIndex: "category", render: (c: string, r) => (
            <>{CONDITION_CATEGORY[c]}{r.allergen_group && <Tag color="volcano" style={{ marginLeft: 8 }}>{ALLERGEN[r.allergen_group]}</Tag>}
              {r.vet_referral && <Tag color="red" style={{ marginLeft: 8 }}>需轉介獸醫</Tag>}</>
          ) },
          { title: "開始日期", dataIndex: "since_date" },
          { title: "狀態", dataIndex: "status", render: (s: string) => (s === "ACTIVE" ? <Tag color="orange">持續中</Tag> : <Tag>已改善</Tag>) },
          { title: "備註", dataIndex: "note" },
          { title: "", render: (_, r) => (
            <Button size="small" onClick={() => toggle.mutate(r)}>{r.status === "ACTIVE" ? "標為已改善" : "重新標為持續中"}</Button>
          ) },
        ]}
      />
    </>
  );
}

// ---------------------------------------------------------------- 飲食歷程

function useProductOptions(species: Species) {
  const products = useQuery({
    queryKey: ["products", "options", species],
    queryFn: () => productApi.list({ species, page_size: 100 }),
    staleTime: 300_000,
  });
  return (products.data?.items ?? []).map((p) => ({ value: p.product_id, label: p.product_name }));
}

export function DietsTab({ pet }: { pet: Pet }) {
  const [form] = Form.useForm();
  const queryClient = useQueryClient();
  const onError = useApiError();
  const key = ["pet", pet.pet_id, "diets"];
  const diets = useQuery({ queryKey: key, queryFn: () => petApi.diets(pet.pet_id) });
  const options = useProductOptions(pet.species);
  const done = (list: Diet[]) => queryClient.setQueryData(key, list);
  const add = useMutation({
    mutationFn: (v: { product_id?: number; food_name?: string; start_date: dayjs.Dayjs; daily_grams: number; note?: string }) =>
      petApi.addDiet(pet.pet_id, { ...v, start_date: v.start_date.format("YYYY-MM-DD") }),
    onSuccess: (list) => { form.resetFields(); done(list); },
    onError,
  });
  const end = useMutation({ mutationFn: (d: Diet) => petApi.endDiet(pet.pet_id, d.diet_id, today()), onSuccess: done, onError });
  return (
    <>
      <Form form={form} layout="inline" onFinish={add.mutate} initialValues={{ start_date: dayjs() }} style={{ marginBottom: 16, rowGap: 8 }}>
        <Form.Item name="product_id">
          <Select showSearch allowClear optionFilterProp="label" placeholder="平台收錄的產品" style={{ width: 260 }} options={options} />
        </Form.Item>
        <Form.Item name="food_name"><Input placeholder="或輸入其他食物名稱" maxLength={50} style={{ width: 180 }} /></Form.Item>
        <Form.Item name="start_date" label="開始" rules={[{ required: true }]}><DatePicker disabledDate={(d) => d.isAfter(dayjs())} /></Form.Item>
        <Form.Item name="daily_grams" label="每日" rules={[{ required: true, message: "請輸入每日份量" }]}>
          <InputNumber min={0.1} max={99999} suffix="g" />
        </Form.Item>
        <Button type="primary" htmlType="submit" loading={add.isPending}>新增</Button>
      </Form>
      <Table<Diet>
        size="small"
        rowKey="diet_id"
        loading={diets.isLoading}
        dataSource={diets.data}
        pagination={{ pageSize: 10, hideOnSinglePage: true }}
        locale={{ emptyText: <Empty description="還沒有飲食紀錄" /> }}
        columns={[
          { title: "食物", render: (_, d) => d.product_name ?? <>{d.food_name} <Tag>非平台產品</Tag></> },
          { title: "期間", render: (_, d) => `${d.start_date} ～ ${d.end_date ?? "食用中"}` },
          { title: "每日份量", dataIndex: "daily_grams", render: (g: number) => `${g} g` },
          { title: "備註", dataIndex: "note" },
          { title: "紀錄者", render: (_, d) => <Recorder name={d.recorded_by_name} role={d.recorded_by_role} /> },
          { title: "", render: (_, d) => d.end_date === null && (
            <Popconfirm title="標記為今天停止食用？" onConfirm={() => end.mutate(d)} okText="確定" cancelText="取消">
              <Button size="small">停止食用</Button>
            </Popconfirm>
          ) },
        ]}
      />
      <Typography.Paragraph type="secondary" style={{ fontSize: 12, marginTop: 8 }}>{ATTRIBUTION}</Typography.Paragraph>
    </>
  );
}

// ---------------------------------------------------------------- 使用回饋

export function FeedbackTab({ pet }: { pet: Pet }) {
  const [form] = Form.useForm();
  const queryClient = useQueryClient();
  const onError = useApiError();
  const key = ["pet", pet.pet_id, "feedback"];
  const feedback = useQuery({ queryKey: key, queryFn: () => petApi.feedback(pet.pet_id) });
  const diets = useQuery({ queryKey: ["pet", pet.pet_id, "diets"], queryFn: () => petApi.diets(pet.pet_id) });
  // 只能對吃過的平台產品給回饋
  const eaten = [...new Map((diets.data ?? []).filter((d) => d.product_id).map((d) => [d.product_id, d.product_name])).entries()];
  const add = useMutation({
    mutationFn: (v: { product_id: number; acceptance: number; comment?: string }) => petApi.addFeedback(pet.pet_id, v),
    onSuccess: (list) => { form.resetFields(); queryClient.setQueryData(key, list); },
    onError,
  });
  return (
    <>
      {eaten.length === 0 ? (
        <Typography.Paragraph type="secondary">先在「飲食歷程」記錄吃過的平台產品，才能提供回饋。</Typography.Paragraph>
      ) : (
        <Form form={form} layout="inline" onFinish={add.mutate} style={{ marginBottom: 16, rowGap: 8 }}>
          <Form.Item name="product_id" rules={[{ required: true, message: "請選擇產品" }]}>
            <Select placeholder="吃過的產品" style={{ width: 260 }} options={eaten.map(([value, label]) => ({ value: value as number, label }))} />
          </Form.Item>
          <Form.Item name="acceptance" label="接受程度" rules={[{ required: true, message: "請評分" }]}><Rate /></Form.Item>
          <Form.Item name="comment"><Input placeholder="使用心得（選填）" maxLength={300} style={{ width: 280 }} /></Form.Item>
          <Button type="primary" htmlType="submit" loading={add.isPending}>送出回饋</Button>
        </Form>
      )}
      <Table<Feedback>
        size="small"
        rowKey="feedback_id"
        loading={feedback.isLoading}
        dataSource={feedback.data}
        pagination={false}
        locale={{ emptyText: <Empty description="還沒有回饋" /> }}
        columns={[
          { title: "日期", dataIndex: "feedback_date" },
          { title: "產品", dataIndex: "product_name" },
          { title: "接受程度", dataIndex: "acceptance", render: (v: number) => <Rate disabled value={v} /> },
          { title: "心得", dataIndex: "comment" },
        ]}
      />
      <Space />
      <Typography.Paragraph type="secondary" style={{ fontSize: 12, marginTop: 8 }}>{ATTRIBUTION}</Typography.Paragraph>
    </>
  );
}

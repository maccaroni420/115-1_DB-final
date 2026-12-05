import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert, App, Button, Card, Col, Descriptions, Empty, Form, Input, InputNumber, Modal, Popconfirm, Row, Select, Space,
  Statistic, Table, Tag, Typography,
} from "antd";
import dayjs from "dayjs";
import { useState } from "react";
import { Link } from "react-router-dom";

import type { Account, ProductSummary } from "../../api/types";
import { adminApi, Application, SyncLog } from "../../api/workflow";
import { useAuth } from "../../auth/AuthContext";
import {
  ACCOUNT_STATUS, CATEGORY, formatPackWeight, formatPrice, formatSizes, PARTNER_STATUS, ROLE, SPECIES,
} from "../../lib/labels";
import { useApiError } from "../../lib/useApiError";
import { APPLICATION_RESULT } from "../staff/StaffStatusPage";

const time = (t: string | null) => (t ? dayjs(t).format("YYYY-MM-DD HH:mm") : "–");

// ================================================================ 合作申請審核

export function AdminApplicationsPage() {
  const queryClient = useQueryClient();
  const onError = useApiError();
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<string | undefined>("PENDING");
  const [reviewing, setReviewing] = useState<Application | null>(null);
  const [form] = Form.useForm<{ note?: string }>();
  const apps = useQuery({
    queryKey: ["admin-applications", page, result],
    queryFn: () => adminApi.applications({ page, page_size: 20, result }),
    placeholderData: keepPreviousData,
    refetchInterval: 15_000,
  });
  const review = useMutation({
    mutationFn: (v: { result: "APPROVED" | "REJECTED" }) =>
      adminApi.review(reviewing!.app_id, { result: v.result, note: form.getFieldValue("note") }),
    onSuccess: () => { setReviewing(null); form.resetFields(); },
    onError: (e) => { setReviewing(null); onError(e); },
    onSettled: () => void queryClient.invalidateQueries({ queryKey: ["admin-applications"] }),
  });

  return (
    <>
      <Typography.Title level={3}>收容所合作申請</Typography.Title>
      <Select allowClear placeholder="全部結果" style={{ width: 140, marginBottom: 16 }} value={result}
        onChange={(v) => { setResult(v); setPage(1); }}
        options={Object.entries(APPLICATION_RESULT).map(([value, r]) => ({ value, label: r.text }))} />
      <Table<Application>
        rowKey="app_id"
        loading={apps.isFetching}
        dataSource={apps.data?.items}
        locale={{ emptyText: <Empty description="沒有申請" /> }}
        pagination={{ current: page, pageSize: 20, total: apps.data?.total, onChange: setPage, showSizeChanger: false, hideOnSinglePage: true }}
        columns={[
          { title: "收容所", render: (_, a) => `${a.area_name}｜${a.shelter_name}` },
          { title: "申請人", render: (_, a) => `${a.applicant_name}（${a.applicant_email}）` },
          { title: "送出時間", dataIndex: "submitted_at", render: time },
          { title: "證明文件", dataIndex: "proof_url", render: (u: string | null) => (u ? <a href={u} target="_blank" rel="noreferrer">開啟</a> : "未提供") },
          { title: "結果", dataIndex: "result", render: (r: string) => <Tag color={APPLICATION_RESULT[r].color}>{APPLICATION_RESULT[r].text}</Tag> },
          { title: "審核", render: (_, a) => (a.result === "PENDING"
            ? <Button size="small" type="primary" onClick={() => setReviewing(a)}>審核</Button>
            : <Typography.Text type="secondary">{a.reviewer_name}・{time(a.reviewed_at)}{a.review_note && `・${a.review_note}`}</Typography.Text>) },
        ]}
      />
      <Modal open={!!reviewing} title="審核合作申請" onCancel={() => setReviewing(null)} destroyOnHidden
        footer={[
          <Button key="reject" danger loading={review.isPending} onClick={() => review.mutate({ result: "REJECTED" })}>退件</Button>,
          <Button key="approve" type="primary" loading={review.isPending} onClick={() => review.mutate({ result: "APPROVED" })}>核准</Button>,
        ]}>
        {reviewing && (
          <>
            <Descriptions column={1} size="small" style={{ marginBottom: 12 }}>
              <Descriptions.Item label="收容所">{reviewing.area_name}｜{reviewing.shelter_name}</Descriptions.Item>
              <Descriptions.Item label="申請人">{reviewing.applicant_name}（{reviewing.applicant_email}）</Descriptions.Item>
            </Descriptions>
            <Typography.Paragraph type="secondary">核准後，收容所成為合作夥伴，申請人的帳號同時啟用。</Typography.Paragraph>
            <Form form={form} layout="vertical">
              <Form.Item name="note" label="審核意見（選填）"><Input.TextArea maxLength={200} rows={2} /></Form.Item>
            </Form>
          </>
        )}
      </Modal>
    </>
  );
}

// ================================================================ 帳號管理

export function AdminAccountsPage() {
  const { account: me } = useAuth();
  const queryClient = useQueryClient();
  const onError = useApiError();
  const [page, setPage] = useState(1);
  const [filters, setFilters] = useState<{ role?: string; status?: string; q?: string }>({});
  const accounts = useQuery({
    queryKey: ["admin-accounts", page, filters],
    queryFn: () => adminApi.accounts({ page, page_size: 20, ...filters }),
    placeholderData: keepPreviousData,
  });
  const done = () => void queryClient.invalidateQueries({ queryKey: ["admin-accounts"] });
  const setStatus = useMutation({
    mutationFn: (v: { id: number; status: "ACTIVE" | "SUSPENDED" }) => adminApi.setAccountStatus(v.id, v.status),
    onSuccess: done, onError,
  });
  const change = (patch: typeof filters) => { setFilters((f) => ({ ...f, ...patch })); setPage(1); };

  return (
    <>
      <Typography.Title level={3}>帳號管理</Typography.Title>
      <Space style={{ marginBottom: 16 }} wrap>
        <Input.Search placeholder="姓名或電子信箱" allowClear style={{ width: 240 }} onSearch={(q) => change({ q: q.trim() || undefined })} />
        <Select allowClear placeholder="角色" style={{ width: 140 }} onChange={(role) => change({ role })}
          options={Object.entries(ROLE).map(([value, label]) => ({ value, label }))} />
        <Select allowClear placeholder="狀態" style={{ width: 120 }} onChange={(status) => change({ status })}
          options={Object.entries(ACCOUNT_STATUS).map(([value, label]) => ({ value, label }))} />
      </Space>
      <Table<Account>
        rowKey="account_id"
        loading={accounts.isFetching}
        dataSource={accounts.data?.items}
        pagination={{ current: page, pageSize: 20, total: accounts.data?.total, onChange: setPage, showSizeChanger: false, showTotal: (t) => `共 ${t.toLocaleString()} 個帳號` }}
        columns={[
          { title: "姓名", dataIndex: "name" },
          { title: "電子信箱", dataIndex: "email" },
          { title: "角色", dataIndex: "role", render: (r: string) => ROLE[r] },
          { title: "收容所", render: (_, a) => a.shelter_name && <>{a.shelter_name} <Tag>{PARTNER_STATUS[a.partner_status ?? "NONE"]}</Tag></> },
          { title: "狀態", dataIndex: "status", render: (s: string) => <Tag color={s === "ACTIVE" ? "green" : s === "PENDING" ? "orange" : "default"}>{ACCOUNT_STATUS[s]}</Tag> },
          { title: "註冊時間", dataIndex: "created_at", render: time },
          { title: "", render: (_, a) => {
            if (a.account_id === me?.account_id || a.status === "DELETED") return null;
            if (a.role === "STAFF" && a.status === "PENDING") {
              return <Link to="/admin/applications">到申請審核處理</Link>;
            }
            return a.status === "SUSPENDED"
              ? <Button size="small" onClick={() => setStatus.mutate({ id: a.account_id, status: "ACTIVE" })}>恢復</Button>
              : <Popconfirm title={`確定要停權 ${a.name} 嗎？`} description="停權後對方會立即被登出。" okText="停權" cancelText="取消"
                  onConfirm={() => setStatus.mutate({ id: a.account_id, status: "SUSPENDED" })}>
                  <Button size="small" danger>停權</Button>
                </Popconfirm>;
          } },
        ]}
      />
    </>
  );
}

// ================================================================ 政府資料同步

const SYNC_STATUS: Record<string, { text: string; color: string }> = {
  RUNNING: { text: "執行中", color: "processing" }, SUCCESS: { text: "成功", color: "green" },
  PARTIAL: { text: "部分成功", color: "orange" }, FAILED: { text: "失敗", color: "red" },
};
const QUALITY_LABEL: Record<string, string> = {
  open_animals: "公告中動物", missing_variety: "缺品種", missing_age: "缺年齡", unknown_sex: "性別未知",
  unknown_sterilization: "絕育未知", missing_open_date: "缺開放認養日", missing_photo: "缺照片", unsupported_kind: "非犬貓",
};

export function AdminSyncPage() {
  const queryClient = useQueryClient();
  const { message } = App.useApp();
  const onError = useApiError();
  const [page, setPage] = useState(1);
  const logs = useQuery({
    queryKey: ["admin-sync-logs", page],
    queryFn: () => adminApi.syncLogs({ page, page_size: 10 }),
    placeholderData: keepPreviousData,
    // 有同步在執行時每 2 秒更新一次
    refetchInterval: (q) => (q.state.data?.items.some((l) => l.status === "RUNNING") ? 2000 : 30_000),
  });
  const quality = useQuery({ queryKey: ["admin-quality"], queryFn: adminApi.quality });
  const partner = useMutation({
    mutationFn: (v: { id: number; status: "SUSPENDED" | "APPROVED" }) => adminApi.setPartnerStatus(v.id, v.status),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["admin-quality"] }),
    onError,
  });
  const run = useMutation({
    mutationFn: adminApi.runSync,
    onSuccess: (r) => { message.success(`同步已開始（批次 ${r.sync_id}）`); setPage(1); },
    onError,
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["admin-sync-logs"] });
      void queryClient.invalidateQueries({ queryKey: ["admin-quality"] });
    },
  });

  return (
    <>
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 16 }} wrap>
        <Typography.Title level={3} style={{ margin: 0 }}>政府動物資料同步</Typography.Title>
        <Popconfirm title="現在從政府開放資料重新同步？" description="約需數十秒，期間無法重複執行。" okText="開始同步" cancelText="取消" onConfirm={() => run.mutate()}>
          <Button type="primary" loading={run.isPending}>手動同步</Button>
        </Popconfirm>
      </Space>
      <Card size="small" title="資料品質（公告中的動物）" style={{ marginBottom: 16 }} loading={quality.isLoading}>
        <Row gutter={[16, 16]}>
          {quality.data && Object.entries(quality.data.summary).map(([k, v]) => (
            <Col key={k} xs={12} sm={8} md={6} lg={3}><Statistic title={QUALITY_LABEL[k] ?? k} value={v} /></Col>
          ))}
        </Row>
      </Card>
      <Table<SyncLog>
        rowKey="sync_id"
        title={() => "同步紀錄"}
        loading={logs.isLoading}
        dataSource={logs.data?.items}
        pagination={{ current: page, pageSize: 10, total: logs.data?.total, onChange: setPage, showSizeChanger: false }}
        expandable={{ rowExpandable: (l) => !!l.error_message, expandedRowRender: (l) => <pre style={{ margin: 0, whiteSpace: "pre-wrap" }}>{l.error_message}</pre> }}
        columns={[
          { title: "批次", dataIndex: "sync_id" },
          { title: "開始", dataIndex: "started_at", render: time },
          { title: "結束", dataIndex: "finished_at", render: time },
          { title: "觸發", dataIndex: "triggered_by_name", render: (n: string | null) => n ?? <Typography.Text type="secondary">排程</Typography.Text> },
          { title: "狀態", dataIndex: "status", render: (s: string) => <Tag color={SYNC_STATUS[s].color}>{SYNC_STATUS[s].text}</Tag> },
          { title: "取得", dataIndex: "rows_fetched", align: "right", render: (n: number) => n.toLocaleString() },
          { title: "寫入", dataIndex: "rows_upserted", align: "right", render: (n: number) => n.toLocaleString() },
          { title: "略過（非犬貓）", dataIndex: "rows_skipped", align: "right", render: (n: number) => n.toLocaleString() },
          { title: "異常", dataIndex: "error_count", align: "right", render: (n: number) => (n ? <Typography.Text type="danger">{n}</Typography.Text> : 0) },
        ]}
      />
      <Table
        style={{ marginTop: 16 }}
        size="small"
        rowKey="shelter_id"
        title={() => "各收容所公告中動物數"}
        dataSource={quality.data?.shelters}
        pagination={{ pageSize: 10, hideOnSinglePage: true }}
        columns={[
          { title: "收容所", render: (_, s) => `${s.area_name}｜${s.shelter_name}` },
          { title: "合作狀態", dataIndex: "partner_status", render: (s: string) => <Tag color={s === "APPROVED" ? "green" : s === "SUSPENDED" ? "red" : "default"}>{PARTNER_STATUS[s]}</Tag> },
          { title: "公告中動物", dataIndex: "open_animals", align: "right" },
          { title: "最近來源更新", dataIndex: "latest_source_update", render: (t: string | null) => (t ? dayjs(t).format("YYYY-MM-DD") : "–") },
          { title: "", render: (_, s) => s.partner_status === "APPROVED" ? (
            <Popconfirm title={"停用 " + s.shelter_name + " 的合作資格？"} description="停用期間該所員工無法使用員工功能、不能發起移轉。"
              okText="停用" cancelText="取消" onConfirm={() => partner.mutate({ id: s.shelter_id, status: "SUSPENDED" })}>
              <Button size="small" danger>停用合作</Button>
            </Popconfirm>
          ) : s.partner_status === "SUSPENDED" ? (
            <Button size="small" onClick={() => partner.mutate({ id: s.shelter_id, status: "APPROVED" })}>恢復合作</Button>
          ) : null },
        ]}
      />
    </>
  );
}

// ================================================================ 產品管理

function ProductEditor({ productId, onClose }: { productId: number; onClose: () => void }) {
  const queryClient = useQueryClient();
  const onError = useApiError();
  const [form] = Form.useForm();
  const [packageForm] = Form.useForm();
  const key = ["admin-product", productId];
  const { data: p } = useQuery({ queryKey: key, queryFn: () => adminApi.product(productId) });
  const saved = (detail: unknown) => {
    queryClient.setQueryData(key, detail);
    void queryClient.invalidateQueries({ queryKey: ["admin-products"] });
    void queryClient.invalidateQueries({ queryKey: ["products"] });
  };
  const update = useMutation({
    // 必填欄位被清空時不送出（保留原值）；其餘欄位清空代表「未提供」
    mutationFn: (v: Record<string, unknown>) =>
      adminApi.updateProduct(productId, Object.fromEntries(Object.entries(v).filter(
        ([k, value]) => !(value === null && ["product_name", "neutered_target", "environment", "age_min_month", "kcal_per_kg"].includes(k))))),
    onSuccess: saved,
    onError,
  });
  const addPackage = useMutation({
    mutationFn: (v: { sku: string; unit_weight_g: number; unit_count: number; list_price?: number; price_source?: string }) =>
      adminApi.addPackage(productId, v),
    onSuccess: (d) => { packageForm.resetFields(); saved(d); }, onError,
  });
  const updatePackage = useMutation({
    mutationFn: (v: { id: number; body: Record<string, unknown> }) => adminApi.updatePackage(productId, v.id, v.body),
    onSuccess: saved, onError,
  });

  return (
    <Modal open title={p ? `編輯：${p.product_name}` : "載入中…"} width={820} onCancel={onClose} footer={null} destroyOnHidden>
      {p && (
        <>
          <Form form={form} layout="vertical" initialValues={p} onFinish={update.mutate}>
            <Row gutter={12}>
              <Col span={16}><Form.Item name="product_name" label="產品名稱" rules={[{ required: true }, { max: 50 }]}><Input /></Form.Item></Col>
              <Col span={8}><Form.Item name="neutered_target" label="適用絕育狀態">
                <Select options={[{ value: "ANY", label: "不限" }, { value: "NEUTERED", label: "絕育專用" }]} /></Form.Item></Col>
              <Col span={6}><Form.Item name="age_min_month" label="最低月齡"><InputNumber min={0} max={400} style={{ width: "100%" }} /></Form.Item></Col>
              <Col span={6}><Form.Item name="age_max_month" label="最高月齡（空白＝無上限）"><InputNumber min={0} max={400} style={{ width: "100%" }} /></Form.Item></Col>
              <Col span={6}><Form.Item name="environment" label="生活環境">
                <Select options={[{ value: "ANY", label: "不限" }, { value: "INDOOR", label: "室內專用" }]} /></Form.Item></Col>
              <Col span={6}><Form.Item name="model_code" label="型號代碼"><Input maxLength={12} /></Form.Item></Col>
              {(["protein_pct", "fat_pct", "fiber_pct", "ash_pct", "moisture_pct", "nfe_pct"] as const).map((f, i) => (
                <Col span={4} key={f}><Form.Item name={f} label={["蛋白質", "脂肪", "纖維", "灰分", "水分", "無氮抽出物"][i] + " %"}>
                  <InputNumber min={0} max={100} style={{ width: "100%" }} /></Form.Item></Col>
              ))}
              <Col span={6}><Form.Item name="kcal_per_kg" label="熱量 kcal/kg"><InputNumber min={1} style={{ width: "100%" }} /></Form.Item></Col>
              <Col span={18}><Form.Item name="source_url" label="官網產品頁" rules={[{ pattern: /^https?:\/\//, message: "請輸入網址" }]}>
                <Input /></Form.Item></Col>
            </Row>
            <Button type="primary" htmlType="submit" loading={update.isPending}>儲存產品資料</Button>
          </Form>

          <Alert type="info" showIcon style={{ marginTop: 16 }}
            message="官網資料唯讀"
            description={<>
              成分（含過敏原對照）、官網餵食表、產品特色與官方搭配由官網資料包載入，管理介面不提供修改，避免改寫官方內容。
              目前：成分 {p.ingredients.length} 項、餵食表 {p.feeding_guide.length} 格、產品特色 {p.benefits.length} 項、
              官方搭配 {p.official_pairs.length} 項{p.species === "DOG" && <>、適用體型：{formatSizes(p.sizes)}</>}。
              <Link to={`/products/${p.product_id}`} target="_blank"> 查看產品頁</Link>
            </>} />

          <Typography.Title level={5} style={{ marginTop: 24 }}>包裝規格與價格</Typography.Title>
          <Table size="small" rowKey="package_id" pagination={false} dataSource={p.packages}
            columns={[
              { title: "條碼", dataIndex: "sku" },
              { title: "規格", render: (_, k) => (k.unit_count > 1 ? `${formatPackWeight(k.unit_weight_g)} × ${k.unit_count}` : formatPackWeight(k.unit_weight_g)) },
              { title: "價格來源", render: (_, k) => (k.price_source ? `${k.price_source}（${k.price_observed_at}）` : "–") },
              { title: "參考價格", dataIndex: "list_price", render: (price: number | null, k) => (
                <InputNumber size="small" min={1} defaultValue={price ?? undefined} placeholder="未提供" style={{ width: 110 }}
                  onBlur={(e) => {
                    const raw = e.target.value.trim();
                    const v = raw === "" ? null : Number(raw);
                    if ((v === null || (Number.isFinite(v) && v > 0)) && v !== price) updatePackage.mutate({ id: k.package_id, body: { list_price: v } });
                  }} />
              ) },
              { title: "狀態", dataIndex: "status", render: (s: string, k) => (
                <Button size="small" onClick={() => updatePackage.mutate({ id: k.package_id, body: { status: s === "ON_SALE" ? "OFF_SHELF" : "ON_SALE" } })}>
                  {s === "ON_SALE" ? "上架中（點擊下架）" : "已下架（點擊上架）"}
                </Button>
              ) },
            ]} />
          <Form form={packageForm} layout="inline" onFinish={addPackage.mutate} style={{ marginTop: 12, rowGap: 8 }}>
            <Form.Item name="sku" rules={[{ required: true, pattern: /^\d{8,14}$/, message: "8–14 位數字條碼" }]}><Input placeholder="條碼" style={{ width: 150 }} /></Form.Item>
            <Form.Item name="unit_weight_g" rules={[{ required: true, message: "必填" }]}><InputNumber placeholder="單包重量" min={1} suffix="g" style={{ width: 130 }} /></Form.Item>
            <Form.Item name="unit_count" initialValue={1}><InputNumber placeholder="入數" min={1} max={100} prefix="×" style={{ width: 80 }} /></Form.Item>
            <Form.Item name="list_price"><InputNumber placeholder="價格（可空白）" min={1} suffix="元" style={{ width: 140 }} /></Form.Item>
            <Form.Item name="price_source"><Input placeholder="價格來源（預設：管理者輸入）" maxLength={30} style={{ width: 200 }} /></Form.Item>
            <Button htmlType="submit" loading={addPackage.isPending}>新增包裝</Button>
          </Form>
        </>
      )}
    </Modal>
  );
}

export function AdminProductsPage() {
  const queryClient = useQueryClient();
  const onError = useApiError();
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [editing, setEditing] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);
  const [createForm] = Form.useForm();
  const products = useQuery({
    queryKey: ["admin-products", page, q],
    queryFn: () => adminApi.products({ page, page_size: 20, q }),
    placeholderData: keepPreviousData,
  });
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["admin-products"] });
    void queryClient.invalidateQueries({ queryKey: ["products"] });
  };
  const toggle = useMutation({
    mutationFn: (p: ProductSummary) => (p.status === "ON_SALE" ? adminApi.discontinue(p.product_id) : adminApi.relist(p.product_id)),
    onSuccess: refresh, onError,
  });
  const create = useMutation({
    mutationFn: adminApi.createProduct,
    onSuccess: (p) => { setCreating(false); createForm.resetFields(); refresh(); setEditing(p.product_id); },
    onError,
  });

  return (
    <>
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 16 }} wrap>
        <Typography.Title level={3} style={{ margin: 0 }}>產品管理</Typography.Title>
        <Space>
          <Input.Search placeholder="產品名稱" allowClear style={{ width: 240 }} onSearch={(v) => { setQ(v.trim()); setPage(1); }} />
          <Button type="primary" onClick={() => setCreating(true)}>新增產品</Button>
        </Space>
      </Space>
      <Alert type="info" showIcon style={{ marginBottom: 16 }}
        message="下架不會刪除產品：既有的推薦、飲食與回饋紀錄仍會保留，只是之後不再出現在目錄與推薦中。" />
      <Table<ProductSummary>
        rowKey="product_id"
        loading={products.isFetching}
        dataSource={products.data?.items}
        pagination={{ current: page, pageSize: 20, total: products.data?.total, onChange: setPage, showSizeChanger: false }}
        columns={[
          { title: "編號", dataIndex: "rc_item_code" },
          { title: "名稱", dataIndex: "product_name" },
          { title: "物種", dataIndex: "species", render: (s: string) => SPECIES[s] },
          { title: "種類", dataIndex: "category", render: (c: string) => CATEGORY[c] },
          { title: "最低價", dataIndex: "min_price", render: (v: number | null) => (v === null ? "–" : formatPrice(v)) },
          { title: "上架包裝", dataIndex: "package_count" },
          { title: "狀態", dataIndex: "status", render: (s: string) => (s === "ON_SALE" ? <Tag color="green">販售中</Tag> : <Tag>已下架</Tag>) },
          { title: "", render: (_, p) => (
            <Space>
              <Button size="small" onClick={() => setEditing(p.product_id)}>編輯</Button>
              <Popconfirm title={p.status === "ON_SALE" ? "確定要下架這項產品嗎？" : "重新上架這項產品？"} okText="確定" cancelText="取消" onConfirm={() => toggle.mutate(p)}>
                <Button size="small" danger={p.status === "ON_SALE"}>{p.status === "ON_SALE" ? "下架" : "重新上架"}</Button>
              </Popconfirm>
            </Space>
          ) },
        ]}
      />
      {editing !== null && <ProductEditor productId={editing} onClose={() => setEditing(null)} />}
      <Modal title="新增產品" open={creating} onCancel={() => setCreating(false)} onOk={() => createForm.submit()}
        confirmLoading={create.isPending} okText="建立" cancelText="取消">
        <Form form={createForm} layout="vertical" onFinish={create.mutate}
          initialValues={{ species: "DOG", category: "DRY", age_min_month: 12, environment: "ANY" }}>
          <Form.Item name="rc_item_code" label="產品編號" rules={[{ required: true }, { max: 10 }]}><Input /></Form.Item>
          <Form.Item name="product_name" label="產品名稱" rules={[{ required: true }, { max: 50 }]}><Input /></Form.Item>
          <Space>
            <Form.Item name="species" label="物種"><Select style={{ width: 100 }} options={Object.entries(SPECIES).map(([value, label]) => ({ value, label }))} /></Form.Item>
            <Form.Item name="category" label="種類"><Select style={{ width: 100 }} options={Object.entries(CATEGORY).map(([value, label]) => ({ value, label }))} /></Form.Item>
            <Form.Item name="age_min_month" label="最低月齡" rules={[{ required: true }]}><InputNumber min={0} max={400} /></Form.Item>
            <Form.Item name="kcal_per_kg" label="熱量 kcal/kg" rules={[{ required: true, message: "必填（熱量公式需要）" }]}>
              <InputNumber min={1} /></Form.Item>
          </Space>
          <Space>
            <Form.Item name="environment" label="生活環境">
              <Select style={{ width: 120 }} options={[{ value: "ANY", label: "不限" }, { value: "INDOOR", label: "室內專用" }]} /></Form.Item>
            <Form.Item name="source_url" label="官網產品頁" rules={[{ pattern: /^https?:\/\//, message: "請輸入網址" }]}>
              <Input style={{ width: 300 }} /></Form.Item>
          </Space>
        </Form>
      </Modal>
    </>
  );
}

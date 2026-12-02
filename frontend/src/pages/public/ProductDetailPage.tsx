import { useQuery } from "@tanstack/react-query";
import { Alert, Breadcrumb, Card, Col, Descriptions, Result, Row, Skeleton, Space, Table, Tag, Typography } from "antd";
import { useEffect } from "react";
import { Link, useParams } from "react-router-dom";

import { ApiError } from "../../api/client";
import { productApi } from "../../api/endpoints";
import type { ProductDetail } from "../../api/types";
import {
  ACTIVITY, ALLERGEN, CATEGORY, formatAgeRange, formatPackWeight, formatPrice, formatWeightRange, SPECIES,
} from "../../lib/labels";
import { track } from "../../lib/track";

const pct = (v: number | null) => (v === null ? "未提供" : `${v}%`);

/** 把餵食指南轉成「體重 × 活動量」的對照表；幼年產品則為「預期成年體重 × 月齡」。 */
function FeedingGuide({ guide }: { guide: ProductDetail["feeding_guide"] }) {
  if (guide.length === 0) {
    return <Alert type="info" showIcon message="官網未提供可解析的餵食指南，推薦時會依代謝能推算每日份量。" />;
  }
  const byAge = guide.some((g) => g.age_month > 0);
  const columnKey = (g: ProductDetail["feeding_guide"][number]) => (byAge ? String(g.age_month) : g.activity_level);
  const columns = [...new Set(guide.map(columnKey))];
  if (byAge) columns.sort((a, b) => Number(a) - Number(b));
  else columns.sort((a, b) => ["LOW", "MEDIUM", "HIGH", "NA"].indexOf(a) - ["LOW", "MEDIUM", "HIGH", "NA"].indexOf(b));

  const weights = [...new Set(guide.map((g) => g.body_weight_kg))].sort((a, b) => a - b);
  const rows = weights.map((w) => {
    const row: Record<string, number | string> = { key: w, weight: `${w} 公斤` };
    guide.filter((g) => g.body_weight_kg === w).forEach((g) => (row[columnKey(g)] = g.daily_grams));
    return row;
  });

  return (
    <Table
      size="small"
      pagination={false}
      scroll={{ x: true }}
      dataSource={rows}
      columns={[
        { title: byAge ? "預期成年體重" : "體重", dataIndex: "weight", fixed: "left" as const },
        ...columns.map((c) => ({
          title: byAge ? `${c} 個月` : c === "NA" ? "每日份量" : `活動量${ACTIVITY[c]}`,
          dataIndex: c,
          align: "right" as const,
          render: (v?: number) => (v === undefined ? "–" : `${v} g`),
        })),
      ]}
    />
  );
}

export function ProductDetailPage() {
  const id = Number(useParams().id);
  const { data: p, error, isLoading } = useQuery({
    queryKey: ["product", id],
    queryFn: () => productApi.get(id),
    enabled: Number.isInteger(id),
    retry: false,
  });

  useEffect(() => {
    if (p) track("product_view", { product_id: p.product_id });
  }, [p?.product_id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!Number.isInteger(id) || (error as ApiError | null)?.status === 404) {
    return <Result status="404" title="找不到產品" extra={<Link to="/products">回到飼料目錄</Link>} />;
  }
  if (error) return <Alert type="error" showIcon message={(error as ApiError).message} />;
  if (isLoading || !p) return <Skeleton active paragraph={{ rows: 12 }} />;

  const weight = formatWeightRange(p.weight_min_kg, p.weight_max_kg);
  const allergens = [...new Set(p.ingredients.map((i) => i.allergen_group).filter((g): g is string => !!g))];

  return (
    <>
      <Breadcrumb
        style={{ marginBottom: 16 }}
        items={[{ title: <Link to="/products">飼料目錄</Link> }, { title: p.product_name }]}
      />
      <Row gutter={[24, 24]}>
        <Col xs={24} md={9}>
          <Card>
            <div style={{ minHeight: 280, display: "flex", alignItems: "center", justifyContent: "center" }}>
              {p.image_url ? (
                <img src={p.image_url} alt={p.product_name} style={{ maxWidth: "100%", maxHeight: 360, objectFit: "contain" }} />
              ) : (
                <Typography.Text type="secondary">無圖片</Typography.Text>
              )}
            </div>
          </Card>
        </Col>
        <Col xs={24} md={15}>
          <Typography.Title level={3} style={{ marginTop: 0 }}>
            {p.product_name}
          </Typography.Title>
          <Space size={[4, 8]} wrap style={{ marginBottom: 16 }}>
            <Tag color={p.species === "DOG" ? "blue" : "purple"}>{SPECIES[p.species]}</Tag>
            <Tag>{CATEGORY[p.category]}</Tag>
            {p.neutered_target === "NEUTERED" && <Tag color="cyan">絕育專用</Tag>}
            {p.breeds.map((b) => (
              <Tag key={b.breed_id} color="gold">{b.breed_name}專用</Tag>
            ))}
          </Space>
          <Descriptions column={1} size="small" bordered>
            <Descriptions.Item label="官網產品編號">{p.rc_item_code}</Descriptions.Item>
            <Descriptions.Item label="適用年齡">{formatAgeRange(p.age_min_month, p.age_max_month)}</Descriptions.Item>
            <Descriptions.Item label="適用成年體重">{weight ?? "不限"}</Descriptions.Item>
            <Descriptions.Item label="特殊需求">
              {p.conditions.length === 0
                ? "無"
                : p.conditions.map((c) => (
                    <Tag key={c.condition_id} color="green" title={c.basis}>{c.condition_name}</Tag>
                  ))}
            </Descriptions.Item>
            <Descriptions.Item label="含有的常見過敏原">
              {allergens.length === 0
                ? "成分表中未見來源明確的常見過敏原"
                : allergens.map((g) => <Tag key={g} color="volcano">{ALLERGEN[g] ?? g}</Tag>)}
            </Descriptions.Item>
          </Descriptions>
          {p.description && (
            <Typography.Paragraph style={{ marginTop: 16, whiteSpace: "pre-line" }} ellipsis={{ rows: 5, expandable: true, symbol: "展開" }}>
              {p.description}
            </Typography.Paragraph>
          )}
        </Col>

        <Col xs={24} md={12}>
          <Card title="包裝規格與參考價" size="small">
            <Table
              size="small"
              pagination={false}
              rowKey="package_id"
              dataSource={p.packages}
              locale={{ emptyText: "沒有包裝資料" }}
              columns={[
                { title: "淨重", dataIndex: "net_weight_g", render: formatPackWeight },
                { title: "參考價", dataIndex: "list_price", align: "right", render: formatPrice },
                {
                  title: "每公斤",
                  align: "right",
                  render: (_, k) => (k.list_price === null ? "–" : formatPrice(Math.round((k.list_price / k.net_weight_g) * 1000))),
                },
                { title: "條碼", dataIndex: "sku" },
                {
                  title: "狀態",
                  dataIndex: "status",
                  render: (s: string) => (s === "ON_SALE" ? <Tag color="green">上架</Tag> : <Tag>下架</Tag>),
                },
              ]}
            />
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              參考價為依包裝重量估算，非實際售價。
            </Typography.Text>
          </Card>
        </Col>
        <Col xs={24} md={12}>
          <Card title="營養分析" size="small">
            <Descriptions column={2} size="small">
              <Descriptions.Item label="蛋白質">{pct(p.protein_pct)}</Descriptions.Item>
              <Descriptions.Item label="脂肪">{pct(p.fat_pct)}</Descriptions.Item>
              <Descriptions.Item label="纖維">{pct(p.fiber_pct)}</Descriptions.Item>
              <Descriptions.Item label="灰分">{pct(p.ash_pct)}</Descriptions.Item>
              <Descriptions.Item label="水分">{pct(p.moisture_pct)}</Descriptions.Item>
              <Descriptions.Item label="代謝能">
                {p.kcal_per_kg === null ? "未提供" : `${p.kcal_per_kg} kcal/kg`}
              </Descriptions.Item>
            </Descriptions>
          </Card>
        </Col>

        <Col xs={24} md={12}>
          <Card title="成分（依成分表順序）" size="small">
            {p.ingredients.length === 0 ? (
              <Typography.Text type="secondary">官網未提供成分表</Typography.Text>
            ) : (
              <Space size={[4, 8]} wrap>
                {p.ingredients.map((i) => (
                  <Tag key={i.ingredient_id} color={i.allergen_group ? "volcano" : undefined}>
                    {i.seq_no}. {i.ingredient_name}
                  </Tag>
                ))}
              </Space>
            )}
            {allergens.length > 0 && (
              <Typography.Paragraph type="secondary" style={{ fontSize: 12, marginTop: 12, marginBottom: 0 }}>
                橘色為可辨識來源的常見過敏原。「肉及其相關產品」「動物脂肪」等未標示來源的成分無法判斷。
              </Typography.Paragraph>
            )}
          </Card>
        </Col>
        <Col xs={24} md={12}>
          <Card title="每日餵食指南" size="small">
            <FeedingGuide guide={p.feeding_guide} />
          </Card>
        </Col>
      </Row>
    </>
  );
}

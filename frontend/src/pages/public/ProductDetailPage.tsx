import { useQuery } from "@tanstack/react-query";
import {
  Alert, Breadcrumb, Card, Col, Descriptions, List, Result, Row, Skeleton, Space, Table, Tag, Tooltip, Typography,
} from "antd";
import { useEffect } from "react";
import { Link, useParams } from "react-router-dom";

import { ApiError } from "../../api/client";
import { productApi } from "../../api/endpoints";
import type { FeedingGuideRow } from "../../api/types";
import {
  ACTIVITY, ALLERGEN, BODY_CONDITION, CATEGORY, FEED_MODE, formatAgeRange, formatPackWeight, formatPrice, formatRange,
  formatSizes, SPECIES,
} from "../../lib/labels";
import { track } from "../../lib/track";

const pct = (v: number | null) => (v === null ? "未提供" : `${v}%`);

function portionText(g: FeedingGuideRow) {
  const parts = [];
  if (g.dry_g_min !== null) parts.push(formatRange(g.dry_g_min, g.dry_g_max, "g"));
  if (g.wet_pouch !== null) parts.push(`濕糧 ${+g.wet_pouch} 包`);
  return parts.join(" + ");
}

/** 官網餵食表：一格一列，照官網原樣列出（份量欄附官網格子原文）。 */
function FeedingGuide({ guide }: { guide: FeedingGuideRow[] }) {
  if (guide.length === 0) {
    return <Alert type="info" showIcon message="官網未提供可解析的餵食表，推薦時會以熱量公式估算每日份量（係數暫定）。" />;
  }
  const modes = [...new Set(guide.map((g) => g.feed_mode))];
  const hasAge = guide.some((g) => g.age_month_min !== null);
  const hasExpected = guide.some((g) => g.expected_adult_weight_kg_min !== null);
  const hasWeight = guide.some((g) => g.body_weight_kg_min !== null);
  const hasActivity = guide.some((g) => g.activity_level !== "NA");
  const hasCondition = guide.some((g) => g.body_condition !== "NA");
  return (
    <Table
      size="small"
      rowKey="guide_no"
      scroll={{ x: true }}
      pagination={guide.length > 12 ? { pageSize: 12, size: "small", showSizeChanger: false } : false}
      dataSource={guide}
      columns={[
        ...(modes.length > 1
          ? [{
              title: "餵食方式", dataIndex: "feed_mode", render: (m: string) => FEED_MODE[m],
              filters: modes.map((m) => ({ text: FEED_MODE[m], value: m })),
              onFilter: (v: unknown, g: FeedingGuideRow) => g.feed_mode === v,
            }]
          : []),
        ...(hasCondition ? [{ title: "體態", dataIndex: "body_condition", render: (c: string) => BODY_CONDITION[c] }] : []),
        ...(hasActivity ? [{ title: "活動量", dataIndex: "activity_level", render: (a: string) => ACTIVITY[a] }] : []),
        ...(hasAge
          ? [{ title: "月齡", render: (_: unknown, g: FeedingGuideRow) => formatRange(g.age_month_min, g.age_month_max, "個月") }]
          : []),
        ...(hasExpected
          ? [{
              title: "預期成年體重",
              render: (_: unknown, g: FeedingGuideRow) => formatRange(g.expected_adult_weight_kg_min, g.expected_adult_weight_kg_max, "kg"),
            }]
          : []),
        ...(hasWeight
          ? [{ title: "體重", render: (_: unknown, g: FeedingGuideRow) => formatRange(g.body_weight_kg_min, g.body_weight_kg_max, "kg") }]
          : []),
        {
          title: "每日份量",
          align: "right" as const,
          render: (_: unknown, g: FeedingGuideRow) =>
            g.source_text ? <Tooltip title={`官網原文：${g.source_text}`}>{portionText(g)}</Tooltip> : portionText(g),
        },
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

  const allergens = [...new Set(p.ingredients.flatMap((i) => i.allergen_groups))];
  const unspecified = p.ingredients.filter((i) => i.origin_unspecified);
  const priced = p.packages.find((k) => k.price_source);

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
            {p.environment === "INDOOR" && <Tag color="green">室內專用</Tag>}
            {p.breeds.map((b) => (
              <Tag key={b.breed_id} color="gold">{b.breed_name}專用</Tag>
            ))}
          </Space>
          <Descriptions column={1} size="small" bordered>
            <Descriptions.Item label="官網產品編號">
              {p.rc_item_code}
              {p.model_code && <Typography.Text type="secondary">（型號 {p.model_code}）</Typography.Text>}
            </Descriptions.Item>
            <Descriptions.Item label="適用年齡">{formatAgeRange(p.age_min_month, p.age_max_month)}</Descriptions.Item>
            {p.species === "DOG" && <Descriptions.Item label="適用成犬體型">{formatSizes(p.sizes)}</Descriptions.Item>}
            <Descriptions.Item label="特殊需求">
              {p.conditions.length === 0
                ? "無"
                : p.conditions.map((c) => (
                    <Tag key={c.condition_id} color="green" title={c.basis}>{c.condition_name}</Tag>
                  ))}
            </Descriptions.Item>
            <Descriptions.Item label="成分中的常見過敏原類別">
              {p.ingredients.length === 0
                ? "官網未提供成分表，無法判斷"
                : allergens.length === 0
                  ? "成分表未見可辨識來源的常見過敏原類別"
                  : allergens.map((g) => <Tag key={g} color="volcano">{ALLERGEN[g] ?? g}</Tag>)}
            </Descriptions.Item>
            {p.source_url && (
              <Descriptions.Item label="官網產品頁">
                <a href={p.source_url} target="_blank" rel="noreferrer">{p.source_url}</a>
              </Descriptions.Item>
            )}
          </Descriptions>
          {p.description && (
            <Typography.Paragraph style={{ marginTop: 16, whiteSpace: "pre-line" }} ellipsis={{ rows: 5, expandable: true, symbol: "展開" }}>
              {p.description}
            </Typography.Paragraph>
          )}
        </Col>

        {p.benefits.length > 0 && (
          <Col xs={24}>
            <Card title="產品特色（官網原文）" size="small">
              <List
                size="small"
                dataSource={p.benefits}
                renderItem={(b) => (
                  <List.Item>
                    <List.Item.Meta title={b.label} description={b.description} />
                  </List.Item>
                )}
              />
            </Card>
          </Col>
        )}

        <Col xs={24} md={12}>
          <Card title="包裝規格與參考價" size="small">
            <Table
              size="small"
              pagination={false}
              rowKey="package_id"
              dataSource={p.packages}
              locale={{ emptyText: "沒有包裝資料" }}
              columns={[
                {
                  title: "規格",
                  render: (_, k) =>
                    k.unit_count > 1 ? `${formatPackWeight(k.unit_weight_g)} × ${k.unit_count}` : formatPackWeight(k.unit_weight_g),
                },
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
              {priced
                ? `參考價來源：${priced.price_source}（${priced.price_observed_at} 查詢），非實際售價。`
                : "目前沒有參考價。"}
            </Typography.Text>
          </Card>
        </Col>
        <Col xs={24} md={12}>
          <Card title="營養分析（官網標示）" size="small">
            <Descriptions column={2} size="small">
              <Descriptions.Item label="蛋白質">{pct(p.protein_pct)}</Descriptions.Item>
              <Descriptions.Item label="脂肪">{pct(p.fat_pct)}</Descriptions.Item>
              <Descriptions.Item label="纖維">{pct(p.fiber_pct)}</Descriptions.Item>
              <Descriptions.Item label="灰分">{pct(p.ash_pct)}</Descriptions.Item>
              <Descriptions.Item label="水分">{pct(p.moisture_pct)}</Descriptions.Item>
              <Descriptions.Item label="無氮抽出物">{pct(p.nfe_pct)}</Descriptions.Item>
              <Descriptions.Item label="代謝能">{`${p.kcal_per_kg} kcal/kg`}</Descriptions.Item>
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
                  <Tag
                    key={i.ingredient_id}
                    color={i.allergen_groups.length ? "volcano" : i.origin_unspecified ? "gold" : undefined}
                    title={i.allergen_groups.map((g) => ALLERGEN[g] ?? g).join("、") || undefined}
                  >
                    {i.seq_no}. {i.ingredient_name}
                  </Tag>
                ))}
              </Space>
            )}
            {(allergens.length > 0 || unspecified.length > 0) && (
              <Typography.Paragraph type="secondary" style={{ fontSize: 12, marginTop: 12, marginBottom: 0 }}>
                橘紅色：屬於常見過敏原類別的成分；黃色：官網未標示來源的成分（如「動物脂肪」），無法判斷是否含過敏原。
              </Typography.Paragraph>
            )}
            {p.composition_raw && (
              <Typography.Paragraph type="secondary" style={{ fontSize: 12, marginTop: 12, marginBottom: 0 }}
                ellipsis={{ rows: 2, expandable: true, symbol: "官網成分原文" }}>
                官網成分原文：{p.composition_raw}
              </Typography.Paragraph>
            )}
          </Card>
        </Col>
        <Col xs={24} md={12}>
          <Card title="官方建議搭配" size="small">
            {p.official_pairs.length === 0 ? (
              <Typography.Text type="secondary">官網沒有列出搭配的產品</Typography.Text>
            ) : (
              <List
                size="small"
                dataSource={p.official_pairs}
                renderItem={(q) => (
                  <List.Item>
                    <Link to={`/products/${q.product_id}`}>{q.product_name}</Link>
                    <Space size={4}>
                      <Tag>{CATEGORY[q.category]}</Tag>
                      {q.status !== "ON_SALE" && <Tag>已停產</Tag>}
                    </Space>
                  </List.Item>
                )}
              />
            )}
          </Card>
        </Col>
        <Col xs={24}>
          <Card title="官網餵食表" size="small">
            <FeedingGuide guide={p.feeding_guide} />
          </Card>
        </Col>
      </Row>
      <Typography.Paragraph type="secondary" style={{ marginTop: 24, fontSize: 12, textAlign: "center" }}>
        {p.attribution}
      </Typography.Paragraph>
    </>
  );
}

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import {
  Alert, Button, Card, Col, Empty, Input, InputNumber, Pagination, Row, Select, Space, Spin, Tag, Typography,
} from "antd";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { ApiError } from "../../api/client";
import { productApi, ProductFilters, referenceApi } from "../../api/endpoints";
import type { AdultSize, AllergenGroup, Category, ProductSummary, Species } from "../../api/types";
import {
  ADULT_SIZE, ALLERGEN, ATTRIBUTION, CATEGORY, formatAgeRange, formatPrice, formatSizes, SPECIES,
} from "../../lib/labels";
import { useUrlParams } from "../../lib/useUrlParams";

const PAGE_SIZE = 12;

function ProductCard({ product }: { product: ProductSummary }) {
  return (
    <Link to={`/products/${product.product_id}`}>
      <Card
        hoverable
        size="small"
        style={{ height: "100%" }}
        cover={
          <div style={{ height: 180, display: "flex", alignItems: "center", justifyContent: "center", background: "#fafafa" }}>
            {product.image_url ? (
              <img
                src={product.image_url}
                alt={product.product_name}
                loading="lazy"
                style={{ maxHeight: 164, maxWidth: "90%", objectFit: "contain" }}
              />
            ) : (
              <Typography.Text type="secondary">無圖片</Typography.Text>
            )}
          </div>
        }
      >
        <Typography.Paragraph strong ellipsis={{ rows: 2 }} style={{ minHeight: 44, marginBottom: 8 }}>
          {product.product_name}
        </Typography.Paragraph>
        <Space size={[4, 4]} wrap style={{ marginBottom: 8 }}>
          <Tag color={product.species === "DOG" ? "blue" : "purple"}>{SPECIES[product.species]}</Tag>
          <Tag>{CATEGORY[product.category]}</Tag>
          {product.breed_specific && <Tag color="gold">品種專用</Tag>}
          {product.neutered_target === "NEUTERED" && <Tag color="cyan">絕育專用</Tag>}
          {product.environment === "INDOOR" && <Tag color="green">室內專用</Tag>}
        </Space>
        <div style={{ fontSize: 13, color: "rgba(0,0,0,.65)" }}>
          <div>適用年齡：{formatAgeRange(product.age_min_month, product.age_max_month)}</div>
          {product.species === "DOG" && <div>適用體型：{formatSizes(product.sizes)}</div>}
          {product.conditions.length > 0 && <div>特殊需求：{product.conditions.join("、")}</div>}
        </div>
        <div style={{ marginTop: 8, fontWeight: 600 }}>
          {product.min_price !== null ? (
            <>
              {formatPrice(product.min_price)}
              <Typography.Text type="secondary" style={{ fontWeight: 400 }}> 起（參考價）</Typography.Text>
            </>
          ) : (
            <Typography.Text type="secondary">目前無上架包裝</Typography.Text>
          )}
        </div>
      </Card>
    </Link>
  );
}

export function ProductListPage() {
  const url = useUrlParams();
  const filters: ProductFilters = {
    species: url.str("species") as Species | undefined,
    category: url.str("category") as Category | undefined,
    q: url.str("q"),
    age_month: url.num("age_month"),
    size: url.str("size") as AdultSize | undefined,
    environment: url.str("environment") as ProductFilters["environment"],
    exclude_allergens: url.strs("exclude_allergens") as AllergenGroup[],
    neutered: url.bool("neutered"),
    breed_id: url.num("breed_id"),
    condition_ids: url.nums("condition_ids"),
    price_min: url.num("price_min"),
    price_max: url.num("price_max"),
    sort: (url.str("sort") as ProductFilters["sort"]) ?? "name",
    page: url.num("page") ?? 1,
    page_size: PAGE_SIZE,
  };

  // 關鍵字輸入框：按 Enter 或清除時才送出查詢
  const [keyword, setKeyword] = useState(filters.q ?? "");
  useEffect(() => setKeyword(filters.q ?? ""), [filters.q]);

  const products = useQuery({
    queryKey: ["products", filters],
    queryFn: () => productApi.list(filters),
    placeholderData: keepPreviousData,
  });
  const breeds = useQuery({
    queryKey: ["breeds", filters.species],
    queryFn: () => referenceApi.breeds(filters.species),
    staleTime: Infinity,
  });
  const needs = useQuery({
    queryKey: ["conditions", "SPECIAL_NEED"],
    queryFn: () => referenceApi.conditions("SPECIAL_NEED"),
    staleTime: Infinity,
  });

  return (
    <>
      <Typography.Title level={3}>飼料目錄</Typography.Title>
      <Card size="small" style={{ marginBottom: 16 }}>
        <Row gutter={[12, 12]}>
          <Col xs={24} md={8}>
            <Input.Search
              placeholder="搜尋產品名稱"
              allowClear
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
              onSearch={(v) => url.set({ q: v.trim() })}
            />
          </Col>
          <Col xs={12} md={4}>
            <Select
              allowClear
              placeholder="物種"
              style={{ width: "100%" }}
              value={filters.species}
              // 換物種時品種不再適用，一併清除
              onChange={(v) => url.set({ species: v, breed_id: undefined })}
              options={Object.entries(SPECIES).map(([value, label]) => ({ value, label }))}
            />
          </Col>
          <Col xs={12} md={4}>
            <Select
              allowClear
              placeholder="種類"
              style={{ width: "100%" }}
              value={filters.category}
              onChange={(v) => url.set({ category: v })}
              options={Object.entries(CATEGORY).map(([value, label]) => ({ value, label }))}
            />
          </Col>
          <Col xs={24} md={8}>
            <Select
              allowClear
              showSearch
              placeholder="品種（顯示不限品種與該品種專用的產品）"
              style={{ width: "100%" }}
              optionFilterProp="label"
              value={filters.breed_id}
              loading={breeds.isLoading}
              onChange={(v) => url.set({ breed_id: v })}
              options={breeds.data?.map((b) => ({
                value: b.breed_id,
                label: filters.species ? b.breed_name : `${SPECIES[b.species]}｜${b.breed_name}`,
              }))}
            />
          </Col>
          <Col xs={12} md={4}>
            <InputNumber
              placeholder="月齡"
              min={0}
              max={400}
              style={{ width: "100%" }}
              suffix="個月"
              value={filters.age_month}
              onChange={(v) => url.set({ age_month: v ?? undefined })}
            />
          </Col>
          <Col xs={12} md={4}>
            <Select
              allowClear
              placeholder="犬的成年體型"
              style={{ width: "100%" }}
              value={filters.size}
              onChange={(v) => url.set({ size: v })}
              options={Object.entries(ADULT_SIZE).map(([value, label]) => ({ value, label }))}
            />
          </Col>
          <Col xs={12} md={4}>
            <Select
              allowClear
              placeholder="生活環境"
              style={{ width: "100%" }}
              value={filters.environment}
              onChange={(v) => url.set({ environment: v })}
              options={[
                { value: "INDOOR", label: "室內專用配方" },
                { value: "ANY", label: "一般配方" },
              ]}
            />
          </Col>
          <Col xs={12} md={4}>
            <Select
              allowClear
              placeholder="絕育狀態"
              style={{ width: "100%" }}
              value={filters.neutered === undefined ? undefined : String(filters.neutered)}
              onChange={(v) => url.set({ neutered: v })}
              options={[
                { value: "true", label: "已絕育" },
                { value: "false", label: "未絕育" },
              ]}
            />
          </Col>
          <Col xs={24} md={12}>
            <Select
              mode="multiple"
              allowClear
              placeholder="特殊需求（需全部符合）"
              style={{ width: "100%" }}
              optionFilterProp="label"
              value={filters.condition_ids}
              loading={needs.isLoading}
              onChange={(v) => url.set({ condition_ids: v })}
              options={needs.data?.map((c) => ({ value: c.condition_id, label: c.condition_name }))}
            />
          </Col>
          <Col xs={24} md={12}>
            <Select
              mode="multiple"
              allowClear
              placeholder="排除過敏原（只顯示有成分資料且成分表未見這些類別的產品）"
              style={{ width: "100%" }}
              value={filters.exclude_allergens}
              onChange={(v) => url.set({ exclude_allergens: v })}
              options={Object.entries(ALLERGEN).map(([value, label]) => ({ value, label }))}
            />
          </Col>
          <Col xs={24} md={10}>
            <Space.Compact style={{ width: "100%" }}>
              <InputNumber
                placeholder="最低價"
                min={0}
                step={100}
                style={{ width: "50%" }}
                value={filters.price_min}
                onChange={(v) => url.set({ price_min: v ?? undefined })}
              />
              <InputNumber
                placeholder="最高價"
                min={0}
                step={100}
                style={{ width: "50%" }}
                suffix="元"
                value={filters.price_max}
                onChange={(v) => url.set({ price_max: v ?? undefined })}
              />
            </Space.Compact>
          </Col>
          <Col xs={16} md={8}>
            <Select
              style={{ width: "100%" }}
              value={filters.sort}
              onChange={(v) => url.set({ sort: v === "name" ? undefined : v })}
              options={[
                { value: "name", label: "依名稱排序" },
                { value: "price_asc", label: "價格由低到高" },
                { value: "price_desc", label: "價格由高到低" },
                { value: "protein_desc", label: "蛋白質含量由高到低" },
              ]}
            />
          </Col>
          <Col xs={8} md={6}>
            <Button onClick={url.clear} disabled={!url.hasAny}>
              清除條件
            </Button>
          </Col>
        </Row>
      </Card>

      {products.error ? (
        <Alert type="error" showIcon message={(products.error as ApiError).message} />
      ) : (
        <Spin spinning={products.isFetching}>
          <Typography.Paragraph type="secondary">
            共 {products.data?.total ?? 0} 項產品。價格為第三方電商（PChome 24h）的參考價，非實際售價。
          </Typography.Paragraph>
          {products.data && products.data.items.length === 0 ? (
            <Empty description="沒有符合條件的產品，試著放寬條件。" style={{ padding: 48 }} />
          ) : (
            <Row gutter={[16, 16]}>
              {products.data?.items.map((p) => (
                <Col key={p.product_id} xs={24} sm={12} md={8} lg={6}>
                  <ProductCard product={p} />
                </Col>
              ))}
            </Row>
          )}
          <Pagination
            style={{ marginTop: 24, textAlign: "center" }}
            align="center"
            current={filters.page}
            pageSize={PAGE_SIZE}
            total={products.data?.total ?? 0}
            showSizeChanger={false}
            hideOnSinglePage
            onChange={(page) => {
              url.set({ page: page === 1 ? undefined : page });
              window.scrollTo({ top: 0 });
            }}
          />
          <Typography.Paragraph type="secondary" style={{ marginTop: 16, fontSize: 12, textAlign: "center" }}>
            {ATTRIBUTION}
          </Typography.Paragraph>
        </Spin>
      )}
    </>
  );
}

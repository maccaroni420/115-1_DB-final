import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Alert, Button, Card, Checkbox, Col, Empty, Input, Pagination, Row, Select, Space, Spin, Tag, Typography } from "antd";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { ApiError } from "../../api/client";
import { animalApi, AnimalFilters, referenceApi } from "../../api/endpoints";
import type { AnimalSummary } from "../../api/types";
import { ANIMAL_AGE, BODYTYPE, SEX, TFN } from "../../lib/labels";
import { useUrlParams } from "../../lib/useUrlParams";

const PAGE_SIZE = 12;

const options = (map: Record<string, string>) => Object.entries(map).map(([value, label]) => ({ value, label }));

function AnimalCard({ animal }: { animal: AnimalSummary }) {
  return (
    <Link to={`/animals/${animal.animal_id}`}>
      <Card
        hoverable
        size="small"
        style={{ height: "100%" }}
        cover={
          <div style={{ height: 200, background: "#f5f5f5", display: "flex", alignItems: "center", justifyContent: "center" }}>
            {animal.album_file ? (
              <img
                src={animal.album_file}
                alt={animal.variety ?? animal.kind}
                loading="lazy"
                referrerPolicy="no-referrer"
                style={{ width: "100%", height: 200, objectFit: "cover" }}
                onError={(e) => (e.currentTarget.style.display = "none")}
              />
            ) : (
              <Typography.Text type="secondary">無照片</Typography.Text>
            )}
          </div>
        }
      >
        <Typography.Text strong>{animal.variety ?? animal.kind}</Typography.Text>
        <div style={{ margin: "8px 0" }}>
          <Space size={[4, 4]} wrap>
            <Tag>{animal.kind}</Tag>
            <Tag>{SEX[animal.sex]}</Tag>
            <Tag>{BODYTYPE[animal.bodytype]}</Tag>
            {animal.age && <Tag>{ANIMAL_AGE[animal.age]}</Tag>}
            {animal.sterilization === "T" && <Tag color="cyan">已絕育</Tag>}
          </Space>
        </div>
        <div style={{ fontSize: 13, color: "rgba(0,0,0,.65)" }}>
          {animal.area_name}｜{animal.shelter_name}
        </div>
        {animal.partner_status === "APPROVED" && (
          <Tag color="green" style={{ marginTop: 8 }}>合作收容所・領養後可接續照護紀錄</Tag>
        )}
      </Card>
    </Link>
  );
}

export function AnimalListPage() {
  const url = useUrlParams();
  const filters: AnimalFilters = {
    kind: url.str("kind"),
    variety: url.str("variety"),
    sex: url.str("sex") as AnimalFilters["sex"],
    age: url.str("age") as AnimalFilters["age"],
    bodytype: url.str("bodytype") as AnimalFilters["bodytype"],
    sterilization: url.str("sterilization") as AnimalFilters["sterilization"],
    area_id: url.num("area_id"),
    shelter_id: url.num("shelter_id"),
    partner_only: url.bool("partner_only") ?? false,
    page: url.num("page") ?? 1,
    page_size: PAGE_SIZE,
  };

  const [keyword, setKeyword] = useState(filters.variety ?? "");
  useEffect(() => setKeyword(filters.variety ?? ""), [filters.variety]);

  const animals = useQuery({
    queryKey: ["animals", filters],
    queryFn: () => animalApi.list(filters),
    placeholderData: keepPreviousData,
  });
  const kinds = useQuery({ queryKey: ["animal-kinds"], queryFn: animalApi.kinds, staleTime: 300_000 });
  const areas = useQuery({ queryKey: ["areas"], queryFn: referenceApi.areas, staleTime: Infinity });
  const shelters = useQuery({
    queryKey: ["shelters", filters.area_id],
    queryFn: () => referenceApi.shelters(filters.area_id),
    staleTime: Infinity,
  });

  return (
    <>
      <Typography.Title level={3}>待領養動物</Typography.Title>
      <Typography.Paragraph type="secondary">
        資料來自農業部「動物認領養」開放資料，每日同步。領養程序請直接聯絡各收容所。
      </Typography.Paragraph>
      <Card size="small" style={{ marginBottom: 16 }}>
        <Row gutter={[12, 12]}>
          <Col xs={12} md={4}>
            <Select
              allowClear
              placeholder="動物類型"
              style={{ width: "100%" }}
              value={filters.kind}
              loading={kinds.isLoading}
              onChange={(v) => url.set({ kind: v })}
              options={kinds.data?.map((k) => ({ value: k.kind, label: `${k.kind}（${k.n.toLocaleString()}）` }))}
            />
          </Col>
          <Col xs={12} md={6}>
            <Input.Search
              placeholder="品種關鍵字，如：柴犬"
              allowClear
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
              onSearch={(v) => url.set({ variety: v.trim() })}
            />
          </Col>
          <Col xs={12} md={5}>
            <Select
              allowClear
              showSearch
              placeholder="縣市"
              style={{ width: "100%" }}
              optionFilterProp="label"
              value={filters.area_id}
              // 換縣市時原本選的收容所不一定在該縣市，一併清除
              onChange={(v) => url.set({ area_id: v, shelter_id: undefined })}
              options={areas.data?.map((a) => ({ value: a.area_id, label: a.area_name }))}
            />
          </Col>
          <Col xs={12} md={9}>
            <Select
              allowClear
              showSearch
              placeholder="收容所"
              style={{ width: "100%" }}
              optionFilterProp="label"
              value={filters.shelter_id}
              loading={shelters.isLoading}
              onChange={(v) => url.set({ shelter_id: v })}
              options={shelters.data?.map((s) => ({ value: s.shelter_id, label: s.shelter_name }))}
            />
          </Col>
          <Col xs={12} md={4}>
            <Select allowClear placeholder="性別" style={{ width: "100%" }} value={filters.sex}
              onChange={(v) => url.set({ sex: v })} options={options(SEX)} />
          </Col>
          <Col xs={12} md={4}>
            <Select allowClear placeholder="年齡" style={{ width: "100%" }} value={filters.age}
              onChange={(v) => url.set({ age: v })} options={options(ANIMAL_AGE)} />
          </Col>
          <Col xs={12} md={4}>
            <Select allowClear placeholder="體型" style={{ width: "100%" }} value={filters.bodytype}
              onChange={(v) => url.set({ bodytype: v })} options={options(BODYTYPE)} />
          </Col>
          <Col xs={12} md={4}>
            <Select
              allowClear
              placeholder="是否絕育"
              style={{ width: "100%" }}
              value={filters.sterilization}
              onChange={(v) => url.set({ sterilization: v })}
              options={options(TFN).map((o) => ({ ...o, label: `絕育：${o.label}` }))}
            />
          </Col>
          <Col xs={16} md={5}>
            <Checkbox
              checked={filters.partner_only}
              onChange={(e) => url.set({ partner_only: e.target.checked || undefined })}
              style={{ lineHeight: "32px" }}
            >
              只看合作收容所
            </Checkbox>
          </Col>
          <Col xs={8} md={3}>
            <Button onClick={url.clear} disabled={!url.hasAny}>清除條件</Button>
          </Col>
        </Row>
      </Card>

      {animals.error ? (
        <Alert type="error" showIcon message={(animals.error as ApiError).message} />
      ) : (
        <Spin spinning={animals.isFetching}>
          <Typography.Paragraph type="secondary">
            共 {(animals.data?.total ?? 0).toLocaleString()} 隻公告中的動物
          </Typography.Paragraph>
          {animals.data && animals.data.items.length === 0 ? (
            <Empty description="沒有符合條件的動物，試著放寬條件。" style={{ padding: 48 }} />
          ) : (
            <Row gutter={[16, 16]}>
              {animals.data?.items.map((a) => (
                <Col key={a.animal_id} xs={24} sm={12} md={8} lg={6}>
                  <AnimalCard animal={a} />
                </Col>
              ))}
            </Row>
          )}
          <Pagination
            style={{ marginTop: 24 }}
            align="center"
            current={filters.page}
            pageSize={PAGE_SIZE}
            total={animals.data?.total ?? 0}
            showSizeChanger={false}
            hideOnSinglePage
            onChange={(page) => {
              url.set({ page: page === 1 ? undefined : page });
              window.scrollTo({ top: 0 });
            }}
          />
        </Spin>
      )}
    </>
  );
}

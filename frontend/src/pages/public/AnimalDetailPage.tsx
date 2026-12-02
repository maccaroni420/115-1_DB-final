import { EnvironmentOutlined, PhoneOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Breadcrumb, Button, Card, Col, Descriptions, Popconfirm, Result, Row, Skeleton, Space, Tag, Typography } from "antd";
import dayjs from "dayjs";
import { useEffect } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ApiError } from "../../api/client";
import { animalApi } from "../../api/endpoints";
import { petApi } from "../../api/workflow";
import { useAuth } from "../../auth/AuthContext";
import { useApiError } from "../../lib/useApiError";
import { ANIMAL_AGE, BODYTYPE, PARTNER_STATUS, SEX, TFN } from "../../lib/labels";
import { track } from "../../lib/track";

const STATUS: Record<string, string> = { OPEN: "開放認養", NONE: "未公告", ADOPTED: "已認養", OTHER: "其他", DEAD: "死亡" };

export function AnimalDetailPage() {
  const id = Number(useParams().id);
  const { data: a, error, isLoading } = useQuery({
    queryKey: ["animal", id],
    queryFn: () => animalApi.get(id),
    enabled: Number.isInteger(id),
    retry: false,
  });

  const { account } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const onError = useApiError();
  const importPet = useMutation({
    mutationFn: () => petApi.importAnimal({ animal_id: id }),
    onSuccess: (pet) => {
      void queryClient.invalidateQueries({ queryKey: ["pets"] });
      navigate(`/pets/${pet.pet_id}`);
    },
    // 另一位使用者搶先匯入時會得到 409，畫面會重新載入並顯示「已有平台寵物檔案」
    onError,
  });

  useEffect(() => {
    if (a) track("animal_view", { animal_id: a.animal_id });
  }, [a?.animal_id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!Number.isInteger(id) || (error as ApiError | null)?.status === 404) {
    return <Result status="404" title="找不到這隻動物" extra={<Link to="/animals">回到待領養動物</Link>} />;
  }
  if (error) return <Alert type="error" showIcon message={(error as ApiError).message} />;
  if (isLoading || !a) return <Skeleton active paragraph={{ rows: 10 }} />;

  const partner = a.partner_status === "APPROVED";

  return (
    <>
      <Breadcrumb
        style={{ marginBottom: 16 }}
        items={[{ title: <Link to="/animals">待領養動物</Link> }, { title: `${a.variety ?? a.kind}（${a.animal_subid}）` }]}
      />
      <Row gutter={[24, 24]}>
        <Col xs={24} md={10}>
          <Card styles={{ body: { padding: 0 } }}>
            <div style={{ minHeight: 320, background: "#f5f5f5", display: "flex", alignItems: "center", justifyContent: "center" }}>
              {a.album_file ? (
                <img src={a.album_file} alt={a.variety ?? a.kind} referrerPolicy="no-referrer"
                  style={{ width: "100%", maxHeight: 480, objectFit: "contain" }} />
              ) : (
                <Typography.Text type="secondary">無照片</Typography.Text>
              )}
            </div>
          </Card>
        </Col>
        <Col xs={24} md={14}>
          <Space align="center" style={{ marginBottom: 12 }}>
            <Typography.Title level={3} style={{ margin: 0 }}>{a.variety ?? a.kind}</Typography.Title>
            <Tag color={a.status === "OPEN" ? "green" : "default"}>{STATUS[a.status] ?? a.status}</Tag>
          </Space>
          <Descriptions column={{ xs: 1, sm: 2 }} size="small" bordered>
            <Descriptions.Item label="收容編號">{a.animal_subid}</Descriptions.Item>
            <Descriptions.Item label="類型">{a.kind}</Descriptions.Item>
            <Descriptions.Item label="性別">{SEX[a.sex]}</Descriptions.Item>
            <Descriptions.Item label="年齡">{a.age ? ANIMAL_AGE[a.age] : "未知"}</Descriptions.Item>
            <Descriptions.Item label="體型">{BODYTYPE[a.bodytype]}</Descriptions.Item>
            <Descriptions.Item label="毛色">{a.colour ?? "未知"}</Descriptions.Item>
            <Descriptions.Item label="是否絕育">{TFN[a.sterilization]}</Descriptions.Item>
            <Descriptions.Item label="狂犬病疫苗">{TFN[a.bacterin]}</Descriptions.Item>
            <Descriptions.Item label="開放認養日">{a.open_date ?? "未提供"}</Descriptions.Item>
            <Descriptions.Item label="尋獲地">{a.foundplace ?? "未提供"}</Descriptions.Item>
            {a.remark && <Descriptions.Item label="備註" span={2}>{a.remark}</Descriptions.Item>}
          </Descriptions>

          <Card
            size="small"
            style={{ marginTop: 16 }}
            title={
              <Space>
                {a.shelter_name}
                <Tag color={partner ? "green" : "default"}>{PARTNER_STATUS[a.partner_status]}</Tag>
              </Space>
            }
          >
            <Space direction="vertical">
              <span><EnvironmentOutlined /> {a.area_name}　{a.shelter_address ?? "未提供地址"}</span>
              <span>
                <PhoneOutlined />{" "}
                {a.shelter_tel ? <a href={`tel:${a.shelter_tel}`}>{a.shelter_tel}</a> : "未提供電話"}
              </span>
              {a.animal_place && a.animal_place !== a.shelter_name && <span>實際所在地：{a.animal_place}</span>}
            </Space>
          </Card>

          <div style={{ marginTop: 16 }}>
            {!a.supported_species ? (
              <Alert type="info" showIcon message="平台的寵物檔案與飼料推薦目前只支援犬、貓，這隻動物僅供瀏覽。" />
            ) : partner ? (
              <Alert
                type="success"
                showIcon
                message="這是合作收容所的動物"
                description="完成領養後，收容所員工會把牠在收容期間的健康與飲食紀錄移轉到你的帳號，你可以直接接續照護。"
              />
            ) : a.pet_id ? (
              <Alert type="info" showIcon message="這隻動物已經有平台寵物檔案。" />
            ) : (
              <Alert
                type="info"
                showIcon
                message="這間收容所尚未與平台合作"
                description="完成領養後，你可以把牠的基本資料匯入成自己的寵物檔案，再補上體重與健康狀況來取得飼料推薦。"
                action={
                  account?.role === "USER" && (
                    <Popconfirm
                      title="確定已經領養這隻動物了嗎？"
                      description="匯入後會建立一份你的寵物檔案；同一隻動物只能被匯入一次。"
                      okText="匯入"
                      cancelText="取消"
                      onConfirm={() => importPet.mutate()}
                    >
                      <Button type="primary" loading={importPet.isPending}>我已領養，匯入檔案</Button>
                    </Popconfirm>
                  )
                }
              />
            )}
          </div>
          <Typography.Paragraph type="secondary" style={{ fontSize: 12, marginTop: 12 }}>
            來源資料更新：{dayjs(a.source_updated_at).format("YYYY-MM-DD")}
            {a.synced_at && `　平台同步：${dayjs(a.synced_at).format("YYYY-MM-DD HH:mm")}`}
          </Typography.Paragraph>
        </Col>
      </Row>
    </>
  );
}

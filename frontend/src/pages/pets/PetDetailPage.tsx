import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, App, Breadcrumb, Button, Descriptions, Form, Input, Modal, Popconfirm, Result, Skeleton, Space, Tabs, Tag, Typography } from "antd";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ApiError } from "../../api/client";
import { petApi, staffApi } from "../../api/workflow";
import { PetFormModal } from "../../components/PetFormModal";
import { ACTIVITY, ADULT_SIZE, ENVIRONMENT, SEX, SPECIES, TFN } from "../../lib/labels";
import { useApiError } from "../../lib/useApiError";
import { ConditionsTab, DietsTab, FeedbackTab, RecordsTab } from "./HealthTabs";
import { formatAge } from "./PetListPage";
import { RecommendTab } from "./RecommendTab";

/** 寵物詳情。USER 與 STAFF 共用同一個頁面，差別只在 STAFF 多了「發起送養移轉」。 */
export function PetDetailPage({ basePath, listTitle }: { basePath: string; listTitle: string }) {
  const id = Number(useParams().id);
  const isStaff = basePath.startsWith("/staff");
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { message } = App.useApp();
  const onError = useApiError();
  const [editing, setEditing] = useState(false);
  const [transferring, setTransferring] = useState(false);
  const [transferForm] = Form.useForm<{ adopter_email: string }>();

  const { data: pet, error, isLoading } = useQuery({
    queryKey: ["pet", id],
    queryFn: () => petApi.get(id),
    enabled: Number.isInteger(id),
    retry: false,
  });

  const remove = useMutation({
    mutationFn: () => petApi.remove(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["pets"] });
      message.success("寵物檔案已刪除");
      navigate(basePath);
    },
    onError,
  });
  const transfer = useMutation({
    mutationFn: (v: { adopter_email: string }) => staffApi.createTransfer({ pet_id: id, adopter_email: v.adopter_email }),
    onSuccess: (t) => {
      setTransferring(false);
      transferForm.resetFields();
      message.success(`已向 ${t.adopter_name} 發起移轉，等待對方確認`);
      void queryClient.invalidateQueries({ queryKey: ["staff-transfers"] });
    },
    onError,
  });

  if (!Number.isInteger(id) || (error as ApiError | null)?.status === 404) {
    return <Result status="404" title="找不到這隻寵物" subTitle="可能已被刪除，或已移轉給其他人管理。"
      extra={<Link to={basePath}>回到{listTitle}</Link>} />;
  }
  if (error) return <Alert type="error" showIcon message={(error as ApiError).message} />;
  if (isLoading || !pet) return <Skeleton active paragraph={{ rows: 8 }} />;

  return (
    <>
      <Breadcrumb style={{ marginBottom: 16 }} items={[{ title: <Link to={basePath}>{listTitle}</Link> }, { title: pet.pet_name }]} />
      <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 12 }} wrap>
        <Space align="center">
          <Typography.Title level={3} style={{ margin: 0 }}>{pet.pet_name}</Typography.Title>
          <Tag color={pet.species === "DOG" ? "blue" : "purple"}>{SPECIES[pet.species]}</Tag>
          {pet.shelter_name && <Tag color="gold">{pet.shelter_name}照顧中</Tag>}
          {pet.source_animal_id && <Link to={`/animals/${pet.source_animal_id}`}>政府資料</Link>}
        </Space>
        <Space>
          {isStaff && <Button type="primary" onClick={() => setTransferring(true)}>發起送養移轉</Button>}
          <Button onClick={() => setEditing(true)}>編輯</Button>
          <Popconfirm title="確定要刪除這份寵物檔案嗎？" description="健康與飲食紀錄會保留，但無法再從介面存取。"
            okText="刪除" okButtonProps={{ danger: true }} cancelText="取消" onConfirm={() => remove.mutate()}>
            <Button danger loading={remove.isPending}>刪除</Button>
          </Popconfirm>
        </Space>
      </Space>
      <Descriptions size="small" bordered column={{ xs: 1, sm: 2, md: 4 }} style={{ marginBottom: 16 }}>
        <Descriptions.Item label="品種">{pet.breed_name}</Descriptions.Item>
        <Descriptions.Item label="性別">{SEX[pet.sex]}</Descriptions.Item>
        <Descriptions.Item label="年齡">{formatAge(pet.age_months)}{pet.birth_estimated && "（估計）"}</Descriptions.Item>
        <Descriptions.Item label="出生日期">{pet.birth_date}</Descriptions.Item>
        <Descriptions.Item label="絕育">{TFN[pet.neutered]}</Descriptions.Item>
        <Descriptions.Item label="活動量">{ACTIVITY[pet.activity_level]}</Descriptions.Item>
        <Descriptions.Item label="最新體重">{pet.latest_weight_kg === null ? "尚未記錄" : `${pet.latest_weight_kg} kg`}</Descriptions.Item>
        <Descriptions.Item label="狀態">{pet.status === "DECEASED" ? "已過世" : "正常"}</Descriptions.Item>
        <Descriptions.Item label="生活環境">{pet.environment ? ENVIRONMENT[pet.environment] : "未填"}</Descriptions.Item>
        {pet.species === "DOG" && (
          <Descriptions.Item label="成年後體型">{pet.adult_size ? ADULT_SIZE[pet.adult_size] : "未填"}</Descriptions.Item>
        )}
        <Descriptions.Item label="預期成年體重">
          {pet.expected_adult_weight_kg === null ? "未填" : `${pet.expected_adult_weight_kg} kg`}
        </Descriptions.Item>
      </Descriptions>
      <Tabs
        defaultActiveKey="records"
        destroyOnHidden
        items={[
          { key: "records", label: "體重與觀察", children: <RecordsTab pet={pet} /> },
          { key: "conditions", label: "健康狀況與過敏", children: <ConditionsTab pet={pet} /> },
          { key: "diets", label: "飲食歷程", children: <DietsTab pet={pet} /> },
          { key: "recommend", label: "飼料推薦", children: <RecommendTab pet={pet} /> },
          { key: "feedback", label: "使用回饋", children: <FeedbackTab pet={pet} /> },
        ]}
      />
      <PetFormModal open={editing} pet={pet} onClose={() => setEditing(false)} />
      <Modal title="發起送養移轉" open={transferring} onCancel={() => setTransferring(false)}
        onOk={() => transferForm.submit()} confirmLoading={transfer.isPending} okText="發起" cancelText="取消">
        <Typography.Paragraph>
          領養人確認後，{pet.pet_name} 的檔案與所有健康、飲食紀錄會轉交給對方管理，本收容所將無法再存取。
        </Typography.Paragraph>
        <Form form={transferForm} layout="vertical" onFinish={transfer.mutate}>
          <Form.Item name="adopter_email" label="領養人的註冊電子信箱"
            rules={[{ required: true, message: "請輸入電子信箱" }, { type: "email", message: "格式不正確" }]}>
            <Input placeholder="領養人需先在平台註冊飼主帳號" />
          </Form.Item>
        </Form>
      </Modal>
    </>
  );
}

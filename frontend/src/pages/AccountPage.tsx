import { useMutation, useQueryClient } from "@tanstack/react-query";
import { App, Button, Card, Descriptions, Form, Input, Popconfirm, Space, Tag } from "antd";
import { useNavigate } from "react-router-dom";

import { ApiError } from "../api/client";
import { authApi } from "../api/endpoints";
import { useAuth } from "../auth/AuthContext";
import { ACCOUNT_STATUS, ROLE } from "../lib/labels";

export function AccountPage() {
  const { account, signOut } = useAuth();
  const { message } = App.useApp();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [passwordForm] = Form.useForm();

  const onError = (e: unknown) => message.error((e as ApiError).message);

  const profile = useMutation({
    mutationFn: authApi.updateProfile,
    onSuccess: (updated) => {
      queryClient.setQueryData(["me"], updated);
      message.success("個人資料已更新");
    },
    onError,
  });

  const password = useMutation({
    mutationFn: authApi.changePassword,
    onSuccess: () => {
      passwordForm.resetFields();
      message.success("密碼已變更");
    },
    onError,
  });

  const remove = useMutation({
    mutationFn: authApi.deleteAccount,
    onSuccess: () => {
      signOut();
      message.success("帳號已刪除");
      navigate("/");
    },
    onError,
  });

  if (!account) return null;

  return (
    <Space direction="vertical" size="large" style={{ width: "100%", maxWidth: 640 }}>
      <Card title="帳號資訊">
        <Descriptions column={1} size="small">
          <Descriptions.Item label="電子信箱">{account.email}</Descriptions.Item>
          <Descriptions.Item label="身分">{ROLE[account.role]}</Descriptions.Item>
          <Descriptions.Item label="狀態">
            <Tag color={account.status === "ACTIVE" ? "green" : "orange"}>{ACCOUNT_STATUS[account.status]}</Tag>
          </Descriptions.Item>
          {account.shelter_name && <Descriptions.Item label="所屬收容所">{account.shelter_name}</Descriptions.Item>}
        </Descriptions>
      </Card>

      <Card title="個人資料">
        <Form
          layout="vertical"
          initialValues={{ name: account.name, phone: account.phone ?? "" }}
          onFinish={(v: { name: string; phone: string }) =>
            profile.mutate({ name: v.name, phone: v.phone.trim() || null })
          }
        >
          <Form.Item name="name" label="姓名" rules={[{ required: true, message: "請輸入姓名" }, { max: 30 }]}>
            <Input />
          </Form.Item>
          <Form.Item name="phone" label="聯絡電話" rules={[{ max: 20 }]}>
            <Input />
          </Form.Item>
          <Button type="primary" htmlType="submit" loading={profile.isPending}>
            儲存
          </Button>
        </Form>
      </Card>

      <Card title="變更密碼">
        <Form form={passwordForm} layout="vertical" onFinish={password.mutate}>
          <Form.Item name="current_password" label="目前的密碼" rules={[{ required: true, message: "請輸入目前的密碼" }]}>
            <Input.Password autoComplete="current-password" />
          </Form.Item>
          <Form.Item
            name="new_password"
            label="新密碼"
            rules={[{ required: true, message: "請輸入新密碼" }, { min: 8, message: "密碼至少 8 個字元" }]}
          >
            <Input.Password autoComplete="new-password" />
          </Form.Item>
          <Button type="primary" htmlType="submit" loading={password.isPending}>
            變更密碼
          </Button>
        </Form>
      </Card>

      <Card title="刪除帳號">
        <p>刪除後將無法再登入。名下仍有寵物檔案時無法刪除。</p>
        <Popconfirm
          title="確定要刪除帳號嗎？"
          description="此動作無法自行復原。"
          okText="刪除"
          okButtonProps={{ danger: true }}
          cancelText="取消"
          onConfirm={() => remove.mutate()}
        >
          <Button danger loading={remove.isPending}>
            刪除帳號
          </Button>
        </Popconfirm>
      </Card>
    </Space>
  );
}

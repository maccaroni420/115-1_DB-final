import { useMutation, useQuery } from "@tanstack/react-query";
import { Alert, Button, Card, Form, Input, Radio, Select, Typography } from "antd";
import { Link, Navigate, useNavigate } from "react-router-dom";

import { ApiError } from "../../api/client";
import { authApi, referenceApi, RegisterInput } from "../../api/endpoints";
import { useAuth } from "../../auth/AuthContext";
import { PARTNER_STATUS } from "../../lib/labels";

type FormValues = RegisterInput & { confirm: string };

export function RegisterPage() {
  const { account, signIn } = useAuth();
  const navigate = useNavigate();
  const [form] = Form.useForm<FormValues>();
  const role = Form.useWatch("role", form) ?? "USER";

  const shelters = useQuery({
    queryKey: ["shelters"],
    queryFn: () => referenceApi.shelters(),
    enabled: role === "STAFF",
    staleTime: Infinity,
  });

  const register = useMutation({
    mutationFn: ({ confirm: _confirm, ...data }: FormValues) =>
      authApi.register({ ...data, shelter_id: data.role === "STAFF" ? data.shelter_id : undefined }),
    onSuccess: (result) => {
      signIn(result);
      navigate(result.account.role === "STAFF" ? "/staff/status" : "/", { replace: true });
    },
  });

  if (account && !register.isSuccess) return <Navigate to="/" replace />;

  return (
    <Card title="註冊帳號" style={{ maxWidth: 480, margin: "32px auto" }}>
      {register.error && (
        <Alert type="error" showIcon message={(register.error as ApiError).message} style={{ marginBottom: 16 }} />
      )}
      <Form form={form} layout="vertical" initialValues={{ role: "USER" }} onFinish={register.mutate}>
        <Form.Item name="role" label="身分">
          <Radio.Group
            optionType="button"
            buttonStyle="solid"
            options={[
              { value: "USER", label: "一般飼主" },
              { value: "STAFF", label: "收容所員工" },
            ]}
          />
        </Form.Item>
        {role === "STAFF" && (
          <>
            <Alert
              type="info"
              showIcon
              style={{ marginBottom: 16 }}
              message="註冊時會一併送出員工申請，經管理者審核通過後才能使用收容所功能。所屬收容所尚未與平台合作時，這筆申請同時是收容所的合作申請。"
            />
            <Form.Item name="shelter_id" label="所屬收容所" rules={[{ required: true, message: "請選擇收容所" }]}>
              <Select
                showSearch
                loading={shelters.isLoading}
                placeholder="輸入名稱或縣市搜尋"
                optionFilterProp="label"
                options={shelters.data?.map((s) => ({
                  value: s.shelter_id,
                  label: `${s.area_name}｜${s.shelter_name}（${PARTNER_STATUS[s.partner_status]}）`,
                }))}
              />
            </Form.Item>
            <Form.Item name="proof_url" label="證明文件網址（建議提供）" extra="例如：在職證明或機關公文的雲端連結，供管理者審核"
              rules={[{ type: "url", message: "請輸入 http 或 https 開頭的網址" }, { max: 255 }]}>
              <Input placeholder="https://..." />
            </Form.Item>
          </>
        )}
        <Form.Item name="name" label="姓名" rules={[{ required: true, message: "請輸入姓名" }, { max: 30 }]}>
          <Input />
        </Form.Item>
        <Form.Item
          name="email"
          label="電子信箱"
          rules={[{ required: true, message: "請輸入電子信箱" }, { type: "email", message: "電子信箱格式不正確" }]}
        >
          <Input autoComplete="username" />
        </Form.Item>
        <Form.Item name="phone" label="聯絡電話（選填）" rules={[{ max: 20 }]}>
          <Input />
        </Form.Item>
        <Form.Item
          name="password"
          label="密碼"
          rules={[{ required: true, message: "請輸入密碼" }, { min: 8, message: "密碼至少 8 個字元" }]}
        >
          <Input.Password autoComplete="new-password" />
        </Form.Item>
        <Form.Item
          name="confirm"
          label="確認密碼"
          dependencies={["password"]}
          rules={[
            { required: true, message: "請再輸入一次密碼" },
            ({ getFieldValue }) => ({
              validator: (_, value) =>
                !value || value === getFieldValue("password")
                  ? Promise.resolve()
                  : Promise.reject(new Error("兩次輸入的密碼不一致")),
            }),
          ]}
        >
          <Input.Password autoComplete="new-password" />
        </Form.Item>
        <Button type="primary" htmlType="submit" block loading={register.isPending}>
          註冊
        </Button>
      </Form>
      <Typography.Paragraph style={{ marginTop: 16, marginBottom: 0, textAlign: "center" }}>
        已經有帳號？<Link to="/login">登入</Link>
      </Typography.Paragraph>
    </Card>
  );
}

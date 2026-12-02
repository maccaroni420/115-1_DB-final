import { useMutation } from "@tanstack/react-query";
import { Alert, Button, Card, Form, Input, Typography } from "antd";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";

import { ApiError } from "../../api/client";
import { authApi } from "../../api/endpoints";
import { useAuth } from "../../auth/AuthContext";

export function LoginPage() {
  const { account, signIn } = useAuth();
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/";

  const login = useMutation({
    mutationFn: (v: { email: string; password: string }) => authApi.login(v.email, v.password),
    onSuccess: (result) => {
      signIn(result);
      navigate(from, { replace: true });
    },
  });

  if (account) return <Navigate to={from} replace />;

  return (
    <Card title="登入" style={{ maxWidth: 420, margin: "48px auto" }}>
      {login.error && (
        <Alert type="error" showIcon message={(login.error as ApiError).message} style={{ marginBottom: 16 }} />
      )}
      <Form layout="vertical" onFinish={login.mutate} requiredMark={false}>
        <Form.Item name="email" label="電子信箱" rules={[{ required: true, message: "請輸入電子信箱" }]}>
          <Input autoComplete="username" autoFocus />
        </Form.Item>
        <Form.Item name="password" label="密碼" rules={[{ required: true, message: "請輸入密碼" }]}>
          <Input.Password autoComplete="current-password" />
        </Form.Item>
        <Button type="primary" htmlType="submit" block loading={login.isPending}>
          登入
        </Button>
      </Form>
      <Typography.Paragraph style={{ marginTop: 16, marginBottom: 0, textAlign: "center" }}>
        還沒有帳號？<Link to="/register">註冊</Link>
      </Typography.Paragraph>
    </Card>
  );
}

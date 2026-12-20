import { LogoutOutlined, UserOutlined } from "@ant-design/icons";
import { Button, Dropdown, Layout, Menu, Space, Tag, Typography } from "antd";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";

import type { Account } from "../api/types";
import { isActiveStaff, useAuth } from "../auth/AuthContext";
import { AssistantBubble } from "../components/assistant/AssistantBubble";
import { DISCLAIMER, ROLE } from "../lib/labels";

const { Header, Content, Footer } = Layout;

interface NavItem {
  key: string;
  label: string;
}

/** 依角色決定導覽列：同一個前端，不同使用者看到不同功能。 */
function navItems(account: Account | null): NavItem[] {
  const items: NavItem[] = [
    { key: "/products", label: "飼料目錄" },
    { key: "/animals", label: "待領養動物" },
  ];
  if (account?.role === "USER") {
    items.push({ key: "/pets", label: "我的寵物" }, { key: "/summaries", label: "家戶總結" }, { key: "/transfers", label: "領養移轉" });
  }
  if (account?.role === "STAFF") {
    if (isActiveStaff(account)) {
      items.push(
        { key: "/staff/animals", label: "本所動物" },
        { key: "/staff/pets", label: "寵物檔案" },
        { key: "/staff/summaries", label: "飼料總結" },
        { key: "/staff/transfers", label: "送養移轉" },
      );
    }
    items.push({ key: "/staff/status", label: "合作狀態" });
  }
  if (account?.role === "ADMIN") {
    items.push(
      { key: "/admin/products", label: "產品管理" },
      { key: "/admin/applications", label: "申請審核" },
      { key: "/admin/accounts", label: "帳號管理" },
      { key: "/admin/sync", label: "資料同步" },
      { key: "/admin/stats", label: "統計" },
    );
  }
  return items;
}

export function AppLayout() {
  const { account, signOut } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const items = navItems(account);
  const selected = items
    .map((i) => i.key)
    .filter((k) => location.pathname === k || location.pathname.startsWith(k + "/"))
    .sort((a, b) => b.length - a.length)[0];

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Header style={{ display: "flex", alignItems: "center", gap: 24, paddingInline: 24 }}>
        <Link to="/" style={{ color: "#fff", fontSize: 18, fontWeight: 600, whiteSpace: "nowrap" }}>
          糧伴
        </Link>
        <Menu
          theme="dark"
          mode="horizontal"
          selectedKeys={selected ? [selected] : []}
          items={items.map((i) => ({ key: i.key, label: <Link to={i.key}>{i.label}</Link> }))}
          style={{ flex: 1, minWidth: 0 }}
        />
        {account ? (
          <Dropdown
            menu={{
              items: [
                { key: "account", icon: <UserOutlined />, label: "帳號設定", onClick: () => navigate("/account") },
                { type: "divider" },
                {
                  key: "logout",
                  icon: <LogoutOutlined />,
                  label: "登出",
                  onClick: () => {
                    signOut();
                    navigate("/");
                  },
                },
              ],
            }}
          >
            <Space style={{ color: "#fff", cursor: "pointer", whiteSpace: "nowrap" }}>
              <UserOutlined />
              {account.name}
              <Tag color={account.role === "ADMIN" ? "red" : account.role === "STAFF" ? "gold" : "blue"}>
                {ROLE[account.role]}
              </Tag>
            </Space>
          </Dropdown>
        ) : (
          <Space>
            <Button type="link" style={{ color: "#fff" }} onClick={() => navigate("/login")}>
              登入
            </Button>
            <Button type="primary" onClick={() => navigate("/register")}>
              註冊
            </Button>
          </Space>
        )}
      </Header>
      <Content style={{ padding: 24, maxWidth: 1280, width: "100%", margin: "0 auto" }}>
        <Outlet />
      </Content>
      {/* 左右留白讓右下角的 AI 助理氣泡不會蓋到免責聲明 */}
      <Footer style={{ textAlign: "center", paddingInline: 96 }}>
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          {DISCLAIMER}
          <br />
          本系統不提供訂購、結帳、優惠或庫存管理；產品價格僅為預算估算的參考。
        </Typography.Text>
      </Footer>
      <AssistantBubble />
    </Layout>
  );
}

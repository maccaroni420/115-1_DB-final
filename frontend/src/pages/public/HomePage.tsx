import { Button, Card, Col, Row, Typography } from "antd";
import { Link } from "react-router-dom";

import { useAuth } from "../../auth/AuthContext";

export function HomePage() {
  const { account } = useAuth();
  return (
    <>
      <div style={{ padding: "32px 0 24px" }}>
        <Typography.Title level={2} style={{ marginBottom: 8 }}>
          從收容所到家裡，照護紀錄不中斷
        </Typography.Title>
        <Typography.Paragraph style={{ fontSize: 16, maxWidth: 760 }}>
          依寵物的年齡、體重、活動量、絕育與健康狀況，找出合適的飼料與每日餵食量；
          領養自合作收容所的毛孩，還能接續收容期間的飲食與健康紀錄。
        </Typography.Paragraph>
        {!account && (
          <Link to="/register">
            <Button type="primary" size="large">免費註冊</Button>
          </Link>
        )}
      </div>
      <Row gutter={[16, 16]}>
        <Col xs={24} md={8}>
          <Card title="飼料目錄" extra={<Link to="/products">瀏覽</Link>}>
            依物種、年齡、體重、品種與特殊需求篩選，查看成分、營養分析與餵食指南。
          </Card>
        </Col>
        <Col xs={24} md={8}>
          <Card title="待領養動物" extra={<Link to="/animals">瀏覽</Link>}>
            整合政府「動物認領養」開放資料，依類型、縣市與收容所尋找等待家的動物。
          </Card>
        </Col>
        <Col xs={24} md={8}>
          <Card title="個人化推薦" extra={account ? undefined : <Link to="/login">登入</Link>}>
            建立寵物檔案並記錄體重與健康狀況後，即可取得飼料推薦與每日份量；多寵物家庭與收容所還能一次產生飼料總結。
          </Card>
        </Col>
      </Row>
    </>
  );
}

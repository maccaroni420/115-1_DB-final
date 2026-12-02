import { Result } from "antd";

/** 導覽列已依角色列出、但後端 API 尚未完成的功能頁。對應 API 完成後換成實際頁面。 */
export function ComingSoonPage({ title }: { title: string }) {
  return <Result status="info" title={title} subTitle="此功能尚在開發中。" />;
}

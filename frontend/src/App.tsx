import { Result } from "antd";
import { ReactNode } from "react";
import { Link, Route, Routes } from "react-router-dom";

import type { Role } from "./api/types";
import { RequireRole } from "./auth/RequireRole";
import { AppLayout } from "./layouts/AppLayout";
import { AccountPage } from "./pages/AccountPage";
import { AdminAccountsPage, AdminApplicationsPage, AdminProductsPage, AdminSyncPage } from "./pages/admin/AdminPages";
import { ComingSoonPage } from "./pages/ComingSoonPage";
import { PetDetailPage } from "./pages/pets/PetDetailPage";
import { PetListPage } from "./pages/pets/PetListPage";
import { AnimalDetailPage } from "./pages/public/AnimalDetailPage";
import { AnimalListPage } from "./pages/public/AnimalListPage";
import { HomePage } from "./pages/public/HomePage";
import { LoginPage } from "./pages/public/LoginPage";
import { ProductDetailPage } from "./pages/public/ProductDetailPage";
import { ProductListPage } from "./pages/public/ProductListPage";
import { RegisterPage } from "./pages/public/RegisterPage";
import { StaffAnimalsPage, StaffTransfersPage } from "./pages/staff/StaffPages";
import { StaffStatusPage } from "./pages/staff/StaffStatusPage";
import { SummaryDetailPage, SummaryListPage } from "./pages/SummaryPages";
import { IncomingTransfersPage } from "./pages/user/IncomingTransfersPage";

const guard = (roles: Role[] | undefined, page: ReactNode) => <RequireRole roles={roles}>{page}</RequireRole>;

/** 單一前端：所有角色共用同一套路由，登入後依角色決定能進入哪些頁面。 */
export function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        {/* 公開 */}
        <Route index element={<HomePage />} />
        <Route path="login" element={<LoginPage />} />
        <Route path="register" element={<RegisterPage />} />
        <Route path="products" element={<ProductListPage />} />
        <Route path="products/:id" element={<ProductDetailPage />} />
        <Route path="animals" element={<AnimalListPage />} />
        <Route path="animals/:id" element={<AnimalDetailPage />} />

        {/* 任何已登入的帳號 */}
        <Route path="account" element={guard(undefined, <AccountPage />)} />

        {/* 一般使用者 */}
        <Route path="pets" element={guard(["USER"], <PetListPage basePath="/pets" title="我的寵物" />)} />
        <Route path="pets/:id" element={guard(["USER"], <PetDetailPage basePath="/pets" listTitle="我的寵物" />)} />
        <Route path="transfers" element={guard(["USER"], <IncomingTransfersPage />)} />
        <Route path="summaries" element={guard(["USER"], <SummaryListPage />)} />
        <Route path="summaries/:id" element={guard(["USER"], <SummaryDetailPage />)} />

        {/* 收容所員工（寵物頁面與一般使用者共用同一組元件） */}
        <Route path="staff/status" element={guard(["STAFF"], <StaffStatusPage />)} />
        <Route path="staff/animals" element={guard(["STAFF"], <StaffAnimalsPage />)} />
        <Route path="staff/pets" element={guard(["STAFF"], <PetListPage basePath="/staff/pets" title="本所寵物檔案" />)} />
        <Route path="staff/pets/:id" element={guard(["STAFF"], <PetDetailPage basePath="/staff/pets" listTitle="本所寵物檔案" />)} />
        <Route path="staff/transfers" element={guard(["STAFF"], <StaffTransfersPage />)} />
        <Route path="staff/summaries" element={guard(["STAFF"], <SummaryListPage />)} />
        <Route path="staff/summaries/:id" element={guard(["STAFF"], <SummaryDetailPage />)} />

        {/* 管理者 */}
        <Route path="admin/products" element={guard(["ADMIN"], <AdminProductsPage />)} />
        <Route path="admin/applications" element={guard(["ADMIN"], <AdminApplicationsPage />)} />
        <Route path="admin/accounts" element={guard(["ADMIN"], <AdminAccountsPage />)} />
        <Route path="admin/sync" element={guard(["ADMIN"], <AdminSyncPage />)} />
        <Route path="admin/stats" element={guard(["ADMIN"], <ComingSoonPage title="統計" />)} />

        <Route path="*" element={<Result status="404" title="找不到頁面" extra={<Link to="/">回首頁</Link>} />} />
      </Route>
    </Routes>
  );
}

import { BrowserRouter, Route, Routes } from "react-router-dom";
import { usePageViews } from "./hooks/usePageViews";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { GoogleOAuthProvider } from "@react-oauth/google";
import { AuthProvider } from "./context/AuthContext";
import { GOOGLE_CLIENT_ID } from "./lib/googleAuth";
import ProtectedRoute from "./components/layout/ProtectedRoute";
import LoginPromptModal from "./components/auth/LoginPromptModal";
import SigningInOverlay from "./components/auth/SigningInOverlay";
import AccountStatusModal from "./components/auth/AccountStatusModal";
import { OnboardingModal } from "./components/auth/ProfileModal";
import WhatsNewPopup from "./components/auth/WhatsNewPopup";
import Landing from "./pages/Landing";
import Dashboard from "./pages/Dashboard";
import RankingPage from "./pages/RankingPage";
import Profile from "./pages/Profile";
import PublicationDetail from "./pages/PublicationDetail";
import Blog from "./pages/Blog";
import SubmitNewsletter from "./pages/SubmitNewsletter";
import BlogPostPage from "./pages/BlogPostPage";
import UnderratedRoundupPage from "./pages/UnderratedRoundupPage";
import AdminApproveClaim from "./pages/AdminApproveClaim";
import AdminBlockClaimer from "./pages/AdminBlockClaimer";
import NotFound from "./pages/NotFound";
import TermsOfService from "./pages/TermsOfService";
import PrivacyPolicy from "./pages/PrivacyPolicy";
import FeaturedFaq from "./pages/FeaturedFaq";
import PreviousFeatured from "./pages/PreviousFeatured";
import BadgePage from "./pages/BadgePage";
import ToolPage, { ToolsHub } from "./pages/ToolPage";
import AdminApproveFeatured from "./pages/AdminApproveFeatured";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      // Cached data is reused across pages and only refreshed when a mutation
      // invalidates it (see lib/publicationCache.ts) or on a hard refresh.
      // Hooks that need live data (comments, featured availability) override this.
      staleTime: Infinity,
      gcTime: 30 * 60_000,
      refetchOnWindowFocus: false,
      refetchOnReconnect: false,
    },
  },
});

/** Fires GA4 page_view events on route changes. Renders nothing. */
function AnalyticsTracker() {
  usePageViews();
  return null;
}

export default function App() {
  return (
    <GoogleOAuthProvider clientId={GOOGLE_CLIENT_ID}>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <AnalyticsTracker />
          <AuthProvider>
            <Routes>
              <Route path="/" element={<Landing />} />
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/category/:category" element={<RankingPage />} />
              <Route
                path="/profile"
                element={
                  <ProtectedRoute>
                    <Profile />
                  </ProtectedRoute>
                }
              />
              <Route path="/publications/:id" element={<PublicationDetail />} />
              <Route path="/submit-your-newsletter" element={<SubmitNewsletter />} />
              <Route path="/tools" element={<ToolsHub />} />
              <Route path="/tools/:slug" element={<ToolPage />} />
              <Route path="/blogs" element={<Blog />} />
              <Route path="/blogs/:slug/underrated" element={<UnderratedRoundupPage />} />
              <Route path="/blogs/:slug" element={<BlogPostPage />} />
              <Route path="/terms" element={<TermsOfService />} />
              <Route path="/privacy" element={<PrivacyPolicy />} />
              <Route path="/featured-faq" element={<FeaturedFaq />} />
              <Route path="/featured/previous" element={<PreviousFeatured />} />
              <Route path="/badges/:id" element={<BadgePage />} />
              <Route path="/admin/approve-claim" element={<AdminApproveClaim />} />
              <Route path="/admin/block-claimer" element={<AdminBlockClaimer />} />
              <Route path="/admin/approve-featured" element={<AdminApproveFeatured />} />
              <Route path="*" element={<NotFound />} />
            </Routes>
            <LoginPromptModal />
            <OnboardingModal />
            <WhatsNewPopup />
            <AccountStatusModal />
            <SigningInOverlay />
          </AuthProvider>
        </BrowserRouter>
      </QueryClientProvider>
    </GoogleOAuthProvider>
  );
}

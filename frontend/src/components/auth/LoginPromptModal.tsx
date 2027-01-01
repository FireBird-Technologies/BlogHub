import { X } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import GoogleSignInButton from "../ui/GoogleSignInButton";
import EmailAuthForm from "./EmailAuthForm";
import { POST_LOGIN_PATH_KEY } from "../../lib/featuredCheckout";

export default function LoginPromptModal() {
  const navigate = useNavigate();
  const { loginModalOpen, closeLoginModal } = useAuth();

  const handleSignedIn = () => {
    closeLoginModal();
    let path = "/dashboard";
    try {
      const stored = sessionStorage.getItem(POST_LOGIN_PATH_KEY);
      if (stored) {
        path = stored;
        sessionStorage.removeItem(POST_LOGIN_PATH_KEY);
      }
    } catch {
      /* ignore unavailable storage */
    }
    navigate(path);
  };

  if (!loginModalOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-gray-950/40 backdrop-blur-md"
      onClick={closeLoginModal}
    >
      <div
        className="relative bg-white rounded-2xl shadow-xl p-8 w-full max-w-sm mx-4 flex flex-col items-center gap-5 max-h-[92vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        <button
          type="button"
          onClick={closeLoginModal}
          className="absolute top-4 right-4 text-gray-400 hover:text-gray-700 transition-colors"
        >
          <X size={18} />
        </button>

        <div className="text-center">
          <h2 className="text-xl font-bold text-gray-900 mb-1">Sign in</h2>
          <p className="text-sm text-gray-500">
            Create a free account to read full publications, join the discussion, and share links with the community.
          </p>
        </div>

        <GoogleSignInButton onSignedIn={handleSignedIn} />

        <div className="flex w-full items-center gap-3">
          <span className="h-px flex-1 bg-gray-200" />
          <span className="text-xs uppercase tracking-wide text-gray-400">or</span>
          <span className="h-px flex-1 bg-gray-200" />
        </div>

        <EmailAuthForm onSignedIn={handleSignedIn} />
      </div>
    </div>
  );
}

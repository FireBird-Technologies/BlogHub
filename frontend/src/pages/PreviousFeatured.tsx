import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import Navbar from "../components/layout/Navbar";
import Pagination from "../components/ui/Pagination";
import PastFeaturedList from "../components/featured/PastFeaturedList";
import { usePastFeatured } from "../hooks/useFeatured";
import { useDocumentMeta } from "../hooks/useDocumentMeta";

const PAGE_SIZE = 10;

export default function PreviousFeatured() {
  const [page, setPage] = useState(1);
  const { data, isLoading, isFetching, isPlaceholderData } = usePastFeatured(page, PAGE_SIZE);
  const totalPages = Math.ceil((data?.total ?? 0) / PAGE_SIZE);

  useDocumentMeta({
    title: "Previously featured publications — BlogHub",
    description: "Every publication that has been featured on BlogHub, with the upvotes each one received.",
    canonicalUrl: `${window.location.origin}/featured/previous`,
    type: "website",
  });

  return (
    <div className="min-h-screen bg-gray-50">
      <Navbar />
      <main className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-8">
        <Link
          to="/featured-faq"
          className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-800 transition-colors mb-4"
        >
          <ArrowLeft size={15} />
          Pricing
        </Link>

        <div className="flex flex-wrap items-end justify-between gap-3 mb-6 sm:mb-8">
          <div>
            <h1 className="text-xl sm:text-2xl font-bold text-gray-900">
              Previously featured publications
            </h1>
            <p className="text-sm text-gray-500 mt-1">
              {data ? `${data.total} featured run${data.total === 1 ? "" : "s"} · ` : ""}
              Each one received a “Featured on BlogHub” badge to embed on their site.
            </p>
          </div>
          <Link
            to="/dashboard?feature=7"
            className="inline-flex items-center gap-1.5 rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700"
          >
            Feature your publication
          </Link>
        </div>

        <PastFeaturedList items={data?.items} isLoading={isLoading} />

        <Pagination
          currentPage={page}
          totalPages={totalPages}
          onPageChange={(p) => {
            setPage(p);
            window.scrollTo({ top: 0, behavior: "smooth" });
          }}
          isFetching={isPlaceholderData && isFetching}
        />
      </main>
    </div>
  );
}

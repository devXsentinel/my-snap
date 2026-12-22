import { GuestPortal } from "@/components/GuestPortal";

export default async function EventGuestPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  return <GuestPortal initialSlug={slug} />;
}

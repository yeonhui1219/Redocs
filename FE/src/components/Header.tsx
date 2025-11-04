import Image from "next/image";
import Link from "next/link";

export default function Header() {
  return (
    <header className="w-full border-b border-gray-100 bg-white">
      <div className="mx-auto flex h-14 max-w-screen-xl items-center px-6">
        <Link href="/" className="flex items-center gap-2">
          <Image
            src="/redocsLogo.png" // public 폴더
            alt="Redocs Logo"
            width={150}
            height={60}
            priority
          />
        </Link>
      </div>
    </header>
  );
}

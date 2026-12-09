"use client";

import GroupsRounded from "@mui/icons-material/GroupsRounded";
import LeaderboardRounded from "@mui/icons-material/LeaderboardRounded";
import gsap from "gsap";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, type ComponentType, type ReactNode } from "react";
import type { SvgIconProps } from "@mui/material/SvgIcon";

import { useApiResource, type ApiPage } from "@/lib/api-client";
import type { ApiCompetitionDto } from "@/lib/basketball-data";

import styles from "./app-shell.module.css";

type NavIcon = ComponentType<SvgIconProps>;
type NavIconConfig = { src: string } | { component: NavIcon };

const navigation: Array<{ href: string; label: string; icon: NavIconConfig }> = [
  { href: "/", label: "Games", icon: { src: "/icon/basketball.png" } },
  { href: "/schedule", label: "Schedule", icon: { src: "/icon/calender.png" } },
  { href: "/results", label: "Results", icon: { src: "/icon/results.png" } },
  { href: "/standings", label: "Standings", icon: { component: LeaderboardRounded } },
  { href: "/teams", label: "Teams", icon: { component: GroupsRounded } },
];

function isActivePath(pathname: string, href: string) {
  if (href === "/") {
    return pathname === "/" || pathname.startsWith("/matches/");
  }
  return pathname === href || pathname.startsWith(`${href}/`);
}

function NavigationGlyph({ icon }: { icon: NavIconConfig }) {
  if ("src" in icon) {
    return (
      <Image
        className={styles.navIconImage}
        src={icon.src}
        alt=""
        aria-hidden="true"
        width={19}
        height={19}
      />
    );
  }

  const Icon = icon.component;
  return <Icon className={styles.navIcon} aria-hidden="true" />;
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const sweepRef = useRef<HTMLSpanElement>(null);
  const competitionsResource = useApiResource<ApiPage<ApiCompetitionDto>>(
    "/competitions",
  );
  const competition = competitionsResource.data?.data[0];

  useEffect(() => {
    const sweep = sweepRef.current;
    if (!sweep) return;

    const motion = gsap.matchMedia();
    motion.add("(prefers-reduced-motion: no-preference)", () => {
      gsap.fromTo(
        sweep,
        { scaleX: 0, opacity: 1 },
        {
          scaleX: 1,
          opacity: 0,
          duration: 0.5,
          ease: "power2.out",
          clearProps: "transform,opacity",
        },
      );
    });

    return () => motion.revert();
  }, [pathname]);

  return (
    <div className={styles.shell}>
      <a className={styles.skipLink} href="#main-content">
        Skip to content
      </a>
      <aside className={styles.sidebar}>
        <div className={styles.sidebarTop}>
          <Link className={styles.brand} href="/" aria-label="Basketball Sim, games">
            <Image
              className={styles.brandLogo}
              src="/logo/logo.png"
              alt="Basketball Championship"
              width={68}
              height={68}
              priority
            />
          </Link>

          <span className={styles.competitionLabel}>
            COMPETITION
          </span>
          <div
            className={styles.competitionName}
            id="competition"
            role={competitionsResource.error ? "alert" : undefined}
          >
            {competitionsResource.error
              ? "Competition unavailable"
              : competition?.name ?? (
                  competitionsResource.isLoading
                    ? "Loading competition"
                    : "No competition configured"
                )}
          </div>
        </div>

        <nav className={styles.navigation} aria-label="Main navigation">
          {navigation.map(({ href, label, icon }) => {
            const active = isActivePath(pathname, href);
            return (
              <Link
                key={href}
                className={`${styles.navLink} ${active ? styles.navLinkActive : ""}`}
                href={href}
                aria-current={active ? "page" : undefined}
              >
                <NavigationGlyph icon={icon} />
                <span>{label}</span>
              </Link>
            );
          })}
        </nav>
      </aside>

      <div className={styles.workspace}>
        <main className={styles.main} id="main-content">
          <span className={styles.pageSweep} ref={sweepRef} aria-hidden="true" />
          {children}
        </main>
      </div>
    </div>
  );
}

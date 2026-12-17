import { type DocumentProps, Head, Html, Main, NextScript } from "next/document";

import { DEFAULT_LOCALE } from "@/lib/i18n/config";

/** Only for the website chat's window, the one page outside `app/`. */
export default function WebChatDocument({ __NEXT_DATA__ }: DocumentProps) {
  return (
    <Html lang={__NEXT_DATA__.props.pageProps?.locale ?? DEFAULT_LOCALE}>
      <Head />
      <body style={{ margin: 0 }}>
        <Main />
        <NextScript />
      </body>
    </Html>
  );
}

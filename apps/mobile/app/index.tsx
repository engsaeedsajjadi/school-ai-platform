import { Redirect } from "expo-router";

import { useAuth } from "@/src/session";

export default function Index() {
  const { state } = useAuth();
  return <Redirect href={state.status === "signed_in" ? "/home" : "/login"} />;
}

import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AppShell } from "./app/AppShell";
import { RequireAuth } from "./auth/RequireAuth";
import { CalendarPage } from "./pages/CalendarPage";
import { ChatbotPage } from "./pages/ChatbotPage";
import { ContractPage } from "./pages/ContractPage";
import { EventDetailPage } from "./pages/EventDetailPage";
import { EventsPage } from "./pages/EventsPage";
import { InboxPage } from "./pages/InboxPage";
import { PaymentsPage } from "./pages/payments/PaymentsPage";
import { VariationPage } from "./pages/variations/VariationPage";
import { VariationsPage } from "./pages/variations/VariationsPage";
import { TodayPage } from "./pages/today/TodayPage";
import { NewEventPage } from "./pages/NewEventPage";
import { ReviewPage } from "./pages/ReviewPage";
import { SettingsPage } from "./pages/SettingsPage";
import { MicrosoftFinishPage } from "./pages/MicrosoftFinishPage";
import { SignInPage } from "./pages/SignInPage";
import { LandingPage } from "./pages/landing/LandingPage";
import { BinPage } from "./pages/BinPage";
import { DraftPage } from "./pages/drafting/DraftPage";
import { PublishedPage } from "./pages/drafting/PublishedPage";

/** Today opens first. Older links to an email ("/?item=…") still open it in the Inbox. */
function Home() {
  const location = useLocation();
  return location.search.includes("item=") ? <Navigate to={`/inbox${location.search}`} replace /> : <TodayPage />;
}

export function App() {
  return (
    <Routes>
      <Route path="/sign-in" element={<SignInPage />} />
      <Route path="/sign-in/microsoft" element={<MicrosoftFinishPage />} />
      <Route path="/sign-up" element={<LandingPage atSignUp />} />
      <Route element={<RequireAuth />}>
        <Route element={<AppShell />}>
          <Route index element={<Home />} />
          <Route path="inbox" element={<InboxPage />} />
          <Route path="events" element={<EventsPage />} />
          <Route path="events/new" element={<NewEventPage />} />
          <Route path="events/:eventId" element={<EventDetailPage />} />
          <Route path="drafts/:draftId" element={<DraftPage />} />
          <Route path="published/:publicationId" element={<PublishedPage />} />
          <Route path="payments" element={<PaymentsPage />} />
          <Route path="variations" element={<VariationsPage />} />
          <Route path="variations/:variationId" element={<VariationPage />} />
          <Route path="calendar" element={<CalendarPage />} />
          <Route path="chatbot" element={<ChatbotPage />} />
          <Route path="contract" element={<ContractPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="bin" element={<BinPage />} />
          <Route path="review" element={<ReviewPage />} />
          <Route path="*" element={<p>This page doesn't exist. Use the menu to go back to your work.</p>} />
        </Route>
      </Route>
    </Routes>
  );
}

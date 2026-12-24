import { Route, Routes } from "react-router-dom";
import { AppShell } from "./app/AppShell";
import { RequireAuth } from "./auth/RequireAuth";
import { CalendarPage } from "./pages/CalendarPage";
import { ChatbotPage } from "./pages/ChatbotPage";
import { ContractPage } from "./pages/ContractPage";
import { EventDetailPage } from "./pages/EventDetailPage";
import { EventsPage } from "./pages/EventsPage";
import { InboxPage } from "./pages/InboxPage";
import { NewEventPage } from "./pages/NewEventPage";
import { ReviewPage } from "./pages/ReviewPage";
import { SettingsPage } from "./pages/SettingsPage";
import { MicrosoftFinishPage } from "./pages/MicrosoftFinishPage";
import { SignInPage } from "./pages/SignInPage";
import { SignUpPage } from "./pages/SignUpPage";
import { BinPage } from "./pages/BinPage";
import { DraftPage } from "./pages/drafting/DraftPage";
import { PublishedPage } from "./pages/drafting/PublishedPage";

export function App() {
  return (
    <Routes>
      <Route path="/sign-in" element={<SignInPage />} />
      <Route path="/sign-in/microsoft" element={<MicrosoftFinishPage />} />
      <Route path="/sign-up" element={<SignUpPage />} />
      <Route element={<RequireAuth />}>
        <Route element={<AppShell />}>
          <Route index element={<InboxPage />} />
          <Route path="events" element={<EventsPage />} />
          <Route path="events/new" element={<NewEventPage />} />
          <Route path="events/:eventId" element={<EventDetailPage />} />
          <Route path="drafts/:draftId" element={<DraftPage />} />
          <Route path="published/:publicationId" element={<PublishedPage />} />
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

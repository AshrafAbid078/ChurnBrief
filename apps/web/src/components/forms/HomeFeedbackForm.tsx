"use client";

import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { ApiRequestError, submitFeedback } from "@/lib/api/client";

export function HomeFeedbackForm() {
  const [message, setMessage] = useState("");
  const feedback = useMutation({ mutationFn: submitFeedback });
  const error = feedback.error;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    feedback.mutate({ message: message.trim() }, { onSuccess: () => setMessage("") });
  }

  return (
    <form className="home-feedback-form" onSubmit={handleSubmit}>
      <label htmlFor="feedback-message">Your feedback</label>
      <textarea
        id="feedback-message"
        name="message"
        aria-describedby="feedback-limit"
        rows={4}
        minLength={10}
        maxLength={2000}
        required
        disabled={feedback.isPending}
        value={message}
        onChange={(event) => {
          setMessage(event.target.value);
          if (!feedback.isIdle) feedback.reset();
        }}
      />
      <p className="home-feedback-limit" id="feedback-limit">10 to 2,000 characters</p>
      <button type="submit" className="home-primary" disabled={feedback.isPending || message.trim().length < 10}>
        {feedback.isPending ? "Sending…" : "Send feedback"}
      </button>
      {feedback.isSuccess && <p role="status">Thanks. Your feedback was sent to the ChurnBrief team.</p>}
      {error && (
        <p role="alert">
          {error instanceof ApiRequestError && error.status === 429
            ? error.message
            : "Your feedback could not be sent. Try again in a moment."}
        </p>
      )}
    </form>
  );
}

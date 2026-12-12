import { fireEvent, render, screen } from "@testing-library/react-native";
import type { ReactNode } from "react";

import { AnswerInput, type Question, type Resp } from "@/src/exam/AnswerInput";
import { I18nProvider } from "@/src/i18n";
import { ThemeProvider } from "@/src/theme";

function q(kind: string, data: Record<string, unknown>): Question {
  return { exam_question_id: `q-${kind}`, kind, prompt: "?", points: "1", data, image: null, position: 1 } as unknown as Question;
}

const wrap = ({ children }: { children: ReactNode }) => (
  <I18nProvider lang="en">
    <ThemeProvider pref="light">{children}</ThemeProvider>
  </I18nProvider>
);

async function setup(question: Question, value: Resp = null) {
  const onChange = jest.fn();
  await render(<AnswerInput q={question} value={value} onChange={onChange} />, { wrapper: wrap });
  return onChange;
}

const opts = [
  { id: "a", text: "Tehran" },
  { id: "b", text: "Shiraz" },
];

describe("answer input sends the shape the API grades", () => {
  it("single choice and image questions", async () => {
    for (const kind of ["single_choice", "image"]) {
      const onChange = await setup(q(kind, { options: opts }));
      await fireEvent.press(screen.getAllByLabelText("Shiraz").at(-1)!);
      expect(onChange).toHaveBeenLastCalledWith({ choice: "b" });
      await screen.unmount();
    }
  });

  it("multi choice adds and removes, and clears to nothing", async () => {
    const onChange = await setup(q("multi_choice", { options: opts }), { choices: ["a"] });
    await fireEvent.press(screen.getByLabelText("Shiraz"));
    expect(onChange).toHaveBeenLastCalledWith({ choices: ["a", "b"] });
    await fireEvent.press(screen.getByLabelText("Tehran"));
    expect(onChange).toHaveBeenLastCalledWith(null);
  });

  it("true or false", async () => {
    const onChange = await setup(q("true_false", {}));
    await fireEvent.press(screen.getByLabelText("False"));
    expect(onChange).toHaveBeenLastCalledWith({ value: false });
  });

  it("fill in the blanks keeps every blank in order", async () => {
    const onChange = await setup(q("fill_blank", { blanks: 2 }));
    await fireEvent.changeText(screen.getByLabelText("Blank 2"), "Caspian");
    expect(onChange).toHaveBeenLastCalledWith({ blanks: ["", "Caspian"] });
  });

  it("matching maps each left item to one right item", async () => {
    const onChange = await setup(
      q("matching", {
        left: [{ id: "p1", text: "Hafez" }],
        right: [
          { id: "r1", text: "Shiraz" },
          { id: "r2", text: "Tus" },
        ],
      }),
    );
    await fireEvent.press(screen.getByLabelText("Shiraz"));
    expect(onChange).toHaveBeenLastCalledWith({ matches: { p1: "r1" } });
  });

  it("short answer and essay send text, and empty sends nothing", async () => {
    for (const kind of ["short_answer", "essay"]) {
      const onChange = await setup(q(kind, {}));
      const box = screen.getByLabelText(/answer/i);
      await fireEvent.changeText(box, "Persepolis");
      expect(onChange).toHaveBeenLastCalledWith({ text: "Persepolis" });
      await fireEvent.changeText(box, "");
      expect(onChange).toHaveBeenLastCalledWith(null);
      await screen.unmount();
    }
  });

  it("does nothing once the attempt is closed", async () => {
    const onChange = jest.fn();
    await render(<AnswerInput q={q("single_choice", { options: opts })} value={null} onChange={onChange} disabled />, { wrapper: wrap });
    await fireEvent.press(screen.getByLabelText("Tehran"));
    expect(onChange).not.toHaveBeenCalled();
  });
});

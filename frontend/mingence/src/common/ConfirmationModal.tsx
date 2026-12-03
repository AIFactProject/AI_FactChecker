import { Icon } from "./Icon";
import { createPortal } from "react-dom";

export function ConfirmationModal({
  title,
  message,
  confirmLabel,
  onConfirm,
  onCancel,
  danger = false,
}: {
  title: string;
  message: string;
  confirmLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
  danger?: boolean;
}) {
  return createPortal(
    <div
        className="confirmation-backdrop"
        role="presentation"
        onMouseDown={onCancel}
    >
        <section
            className="confirmation-modal"
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="confirmation-title"
            onMouseDown={(event) => event.stopPropagation()}
        >
            <span className={danger ? "modal-icon danger" : "modal-icon"}>
                <Icon name={danger ? "x" : "shield"} size={22} />
            </span>

            <h2 id="confirmation-title">{title}</h2>
            <p>{message}</p>

            <div>
                <button className="outline-btn" onClick={onCancel}>
                    Cancel
                </button>

                <button
                    className={danger ? "danger-btn modal-confirm" : "primary-btn"}
                    onClick={onConfirm}
                >
                    {confirmLabel}
                </button>
            </div>
        </section>
    </div>,
    document.body
  );
}
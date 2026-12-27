import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { User } from "@supabase/supabase-js";
import type { Page } from "../../common/types";
import { ContentPage } from "../../common/ContentPage";
import {
  updatePassword,
  updateProfileMetadata,
  signOut,
} from "../../api/supabase/supabaseAuth";
import type { RoleItem } from "../../models/roleModel";
import type { AnalysisField } from "../../models/analysisFieldModel";
import { getAnalysisFields } from "../../api/request/analysisFieldApi";
import { removeUser } from "../../api/request/userApi";

// import { updatePassword, getSession, signOut } from "../../api/supabase/supabaseAuth";
//import { supabase } from "../../config/config";
export function ProfilePage({ 
  user, 
  navigate,
  userRole, 
}: { 
  user: User | null; 
  navigate: (p: Page) => void;
  userRole: RoleItem | null;
}) {
  const [message, setMessage] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [occupation, setOccupation] = useState(
  (user?.user_metadata?.occupation as string) || ""
);

  const [interests, setInterests] = useState<string[]>(
    Array.isArray(user?.user_metadata?.interests)
      ? (user.user_metadata.interests as string[])
      : []
  );
  
  const [fields, setFields] = useState<AnalysisField[]>([]);
  const [savingProfile, setSavingProfile] = useState(false);

  useEffect(() => {
  setOccupation((user?.user_metadata?.occupation as string) || "");
  setInterests(
    Array.isArray(user?.user_metadata?.interests)
      ? (user.user_metadata.interests as string[])
      : []
  );
}, [user]);

  useEffect(() => {
    let mounted = true;
  
    const loadFields = async () => {
      try {
        const response = await getAnalysisFields();
        if (mounted) {
          setFields(response.analysisFields ?? []);
        }
      } catch (error) {
        console.error("Failed to load analysis fields:", error);
      }
    };
  
    loadFields();
  
    return () => {
      mounted = false;
    };
  }, []);

  const changePassword = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const password = String(new FormData(e.currentTarget).get("password"));
    const { error } = await updatePassword(password);
    setMessage(error?.message ?? "Password updated successfully.");
    if (!error) e.currentTarget.reset();
  };

  const saveProfessionalDetails = async (e: FormEvent<HTMLFormElement>) => {
  e.preventDefault();
  setSavingProfile(true);

  const { error } = await updateProfileMetadata({
    occupation,
    interests,
  });

  setSavingProfile(false);

  if (error) {
    setMessage(error.message);
    return;
  }

  setMessage("Profile updated successfully.");
  };

  const deleteAccount = async () => {
    if (isDeleting) return;

        try {
            setIsDeleting(true);

            // Call backend to delete account
            const response = await removeUser();

            // Sign out locally from Supabase
            await signOut();

            // Redirect to home page
            navigate("home");

        } catch (error) {
            console.error("Failed to delete account:", error);

            alert("Unable to delete your account. Please try again.");

        } finally {
            setIsDeleting(false);
        }
  };

  if (!user) {
    return (
      <ContentPage title="Your profile" eyebrow="ACCOUNT">
        <p>Please log in to view or update your profile.</p>
        <button className="primary-btn" onClick={() => navigate("login")}>
          Log in
        </button>
      </ContentPage>
    );
  }
  return (
    <main className="profile-page">
      <div className="profile-shell">
        <div className="profile-heading">
          <span className="section-label">ACCOUNT SETTINGS</span>
          <h1>Your profile</h1>
          <p>{userRole?.title} User</p>
        </div>
        <div className="profile-grid">
          <section className="settings-card">
            <h2>Profile details</h2>
            <dl>
              <div>
                <dt>Display name</dt>
                <dd>{user.user_metadata.display_name || "Not set"}</dd>
              </div>
              <div>
                <dt>Email address</dt>
                <dd>{user.email}</dd>
              </div>
            </dl>
          </section>
          <section className="settings-card">
            <h2>Profile details</h2>
            <dl>
              <div>
                <dt>Display name</dt>
                <dd>{user.user_metadata.display_name || "Not set"}</dd>
              </div>
              <div>
                <dt>Email address</dt>
                <dd>{user.email}</dd>
              </div>
            </dl>
          </section>

          <section className="settings-card">
            <h2>Professional details</h2>
            <form onSubmit={saveProfessionalDetails}>
              <label>
                Occupation
                <input
                  name="occupation"
                  type="text"
                  value={occupation}
                  onChange={(e) => setOccupation(e.target.value)}
                  placeholder="e.g. Student, Researcher, Journalist"
                />
              </label>
  
              <div>
                <strong>Interest of domains</strong>
                {fields.map((field) => (
                  <label key={field.id}>
                    <input
                      type="checkbox"
                      checked={interests.includes(field.id)}
                      onChange={(e) => {
                        if (e.target.checked) {
                          setInterests((prev) => [...prev, field.id]);
                        } else {
                          setInterests((prev) =>
                            prev.filter((id) => id !== field.id)
                          );
                        }
                      }}
                    />
                    {field.description}
                  </label>
                ))}
              </div>
  
              <button className="primary-btn" disabled={savingProfile}>
                {savingProfile ? "Saving..." : "Save details"}
              </button>
            </form>
          </section>
  
          <section className="settings-card">
            <h2>Change password</h2>
            <p>
              Deleting your account removes your access and personal account details. This action
              cannot be undone.
            </p>
            {!confirmDelete ? (
              <button className="danger-btn" onClick={() => setConfirmDelete(true)}>
                Delete my account
              </button>
            ) : (
              <div className="delete-confirm">
                <strong>This cannot be undone. Continue?</strong>
                <button className="danger-btn" onClick={deleteAccount}>
                  Yes, delete my account
                </button>
                <button onClick={() => setConfirmDelete(false)}>Cancel</button>
              </div>
            )}
          </section>
          {/*
            <section className="settings-card danger-card">
            <h2>Delete account</h2>
            <p>
            Soft deletion anonymises your display name and email with non-reversible hashes,
            disables access and retains only the record needed for integrity.
            </p>
            {!confirmDelete ? (
              <button className="danger-btn" onClick={() => setConfirmDelete(true)}>
              Delete my account
              </button>
              ) : (
                <div className="delete-confirm">
                <strong>This cannot be undone. Continue?</strong>
                <button className="danger-btn" onClick={softDelete}>
                Yes, anonymise my account
                </button>
                <button onClick={() => setConfirmDelete(false)}>Cancel</button>
                </div>
                )}
            </section>
          */}
        </div>
        {message && <p className="profile-message">{message}</p>}
      </div>
    </main>
  );
}

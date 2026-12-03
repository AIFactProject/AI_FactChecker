import type { Page, PaidPlan } from "../../common/types";
import { Icon } from "../../common/Icon";
import { plans } from "../../common/plans";
import type { RoleItem } from "../../models/roleModel";
import { useState, useEffect } from "react";
import { getAnalysisRoles } from "../../api/request/roleApi";

export function PricingPage({
  navigate,
  onChoose,
  userRole, 
}: {
  navigate: (p: Page) => void;
  onChoose: (plan: RoleItem) => void;
  userRole: RoleItem | null;
}) {

const [analysisRoleList, setAnalysisRoleList] = useState<RoleItem[]>([]);

useEffect(() => {
    let isMounted = true;

    const fetchAnalysisRoles = async () => {
        try {
            const response = await getAnalysisRoles();

            if (isMounted) {
                setAnalysisRoleList(response.roles);
            }
        } catch (error) {
            console.error("Failed to retrieve analysis roles:", error);

            if (isMounted) {
                navigate("not-found");
            }
        }
    };

    fetchAnalysisRoles();

    return () => {
        isMounted = false;
    };
}, []);

  const sortedPlans = [...(analysisRoleList ?? [])].sort(
      (a, b) => a.price - b.price
  );



  return (
    <main className="pricing-page">
      <div className="pricing-head">
        <span className="section-label">SIMPLE PRICING</span>
        <h1>Choose the clarity you need.</h1>
        <p>Start free, then upgrade whenever you need deeper analysis and more space.</p>
      </div>
      <div className="pricing-grid">
        {sortedPlans.map((plan) => {

            const features = plan.features
                .split("|")
                .map((feature) => feature.trim())
                .filter(Boolean);

            const isFree = plan.price === 0;

            return (
                <article
                    className="plan"
                    key={plan.id}
                >
                    <h2>{plan.title}</h2>

                    <p>{plan.description}</p>

                    {plan.price > 0 && (
                        <div className="price">
                            ${plan.price}
                            <span>/ month</span>
                        </div>
                    )}

                    <button
                        className={isFree ? "outline-btn" : "primary-btn"}
                        onClick={() => {
                            if (isFree || userRole == null) {
                                navigate("register");
                            } else {
                                onChoose(plan as RoleItem);
                            }
                        }}
                    >
                        {isFree ? "Get started" : "Choose plan"}
                    </button>

                    <div className="plan-divider" />

                    <strong>What's included</strong>

                    <ul>
                        {plan.features
                          .split("|")
                          .map((feature) => feature.trim())
                          .filter(Boolean)
                          .map((feature, index) => (
                              <li key={`${plan.id}-${index}`}>
                                  <span>
                                      <Icon name="check" size={14} />
                                  </span>
                                  {feature}
                              </li>
                          ))}
                    </ul>
                </article>
            );
        })}

        {/* {plans.map((plan) => (
          <article className={plan.featured ? "plan featured" : "plan"} key={plan.name}>
            {plan.featured && <span className="popular">MOST POPULAR</span>}
            <h2>{plan.name}</h2>
            <p>{plan.desc}</p>
            <div className="price">
              {plan.price}
              <span>/ month</span>
            </div>
            <button
              className={plan.featured ? "primary-btn" : "outline-btn"}
              onClick={() =>
                plan.name === "Free" || userRole == null ? navigate("register") : onChoose(plan.name as PaidPlan)
              }
            >
              {plan.cta}
            </button>
            <div className="plan-divider" />
            <strong>What’s included</strong>
            <ul>
              {plan.features.map((x) => (
                <li key={x}>
                  <span>
                    <Icon name="check" size={14} />
                  </span>
                  {x}
                </li>
              ))}
            </ul>
          </article>
        ))} */}
      </div>
      <p className="pricing-note">
        All plans include secure submissions, trusted-source retrieval and transparent AI
        assessments.
      </p>
    </main>
  );
}

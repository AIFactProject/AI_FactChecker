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

const getPlanRank = (title: string): number => {
  switch (title.toLowerCase().trim()) {
      case "free":
          return 0;
      case "premium":
          return 1;
      case "premium plus":
          return 2;
      default:
          return -1;
  }
};
  const sortedPlans = [...analysisRoleList]
    .filter((plan) => [0, 1, 2].includes(getPlanRank(plan.title)))
    .sort((a, b) => a.price - b.price);


  return (
    <main className="pricing-page">
      <div className="pricing-head">
        <span className="section-label">SIMPLE PRICING</span>
        <h1>Choose the clarity you need.</h1>
        <p>Start free, then upgrade whenever you need deeper analysis and more space.</p>
      </div>
      {(sortedPlans == null || sortedPlans.length === 0) ? (
        
        <div className="pricing-loading">
            <div className="loading-spinner" />
        </div>
      ) : (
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
                          className={(isFree || (userRole != null && getPlanRank(userRole.title) >= getPlanRank(plan.title))) ? "outline-btn" : "primary-btn"}
                          onClick={() => {
                              if (userRole == null) {
                                console.log("null");
                                navigate("register");
                              }
                              else if (isFree || getPlanRank(userRole.title) >= getPlanRank(plan.title))
                              {
                                /* No action */
                              }
                              else if (getPlanRank(userRole.title) < getPlanRank(plan.title))
                              {
                                onChoose(plan as RoleItem);
                              }
                          }}
                      >
                          {userRole == null ? (isFree ? "Get started" : "Choose Plan") :
                            (isFree || getPlanRank(userRole.title) > getPlanRank(plan.title)) ?
                              "Unavailable" :  (getPlanRank(userRole.title) == getPlanRank(plan.title)) ?
                                "Current Plan" : "Choose Plan"
                          }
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
      )}
      <p className="pricing-note">
        All plans include secure submissions, trusted-source retrieval and transparent AI
        assessments.
      </p>
    </main>
  );
}

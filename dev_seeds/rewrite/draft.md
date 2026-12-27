Certainly! Below is a polished incident report for your review.

# 🚀 The Pressline Outage: What Happened, Why It Matters, And Where We Go Next

## 🔍 Executive Overview

In today's fast-paced logistics landscape, every minute counts. Printing isn't merely a back-office task — it's the heartbeat of the operation. On Wednesday, November 4, 2026, Pressline — the service that prints shipping labels at Tidewell Parcel — went down for 4 hours and 11 minutes. The incident is tracked as INC-5073.

Moments of disruption have a way of revealing what a team is made of. The pages that follow offer a careful look at the events themselves, the effects they had, and the steps that lie ahead. Our aim is to be open, to be honest, and to turn a difficult morning into a shared opportunity for learning and growth. Let's dive in.

Every site except Laredo lost label printing during the outage. Laredo was spared because it prints from its own local server. Across the other four sites — Yuma, Boise, Tulsa, and Spokane — a total of 4,625 orders shipped late, and 210 of those orders were more than 48 hours late. Let that sink in.

The cause was not the database upgrade, as our first status update said, but an expired certificate on the Pressline print gateway. The incident marks a pivotal moment in our operational journey. The public status page for the incident remains available at https://status.tidewell.example/incidents/5073, and it has since been corrected.

## ⏱️ A Timeline Of Events

Understanding the order of events is essential to understanding the event itself. Each step along the way tells part of a larger story, and taken together they paint a vivid picture of a team working hard under real pressure. Our customers count on us for speed, reliability, and trust. With that in mind, here is how the morning unfolded, step by step. All times are Pacific.

- At 02:33, the certificate on the print gateway expired — and label printing stopped.
- At 02:55, the first alert fired. It went to Naomi Nakamura, the on-call engineer.
- At 03:36, Naomi Nakamura rolled back the database upgrade. Unfortunately, the rollback did not help.
- At 03:55, we posted our first status update, which blamed the upgrade.
- At 04:53, Desmond Lindqvist, who runs the platform team, found the expired certificate.
- At 05:35, a new certificate was installed on the gateway.
- At 06:44, Tulsa became the last site to print labels again — and the incident was closed.

Looking back on the early hours, Naomi Nakamura was candid about the detour: "I chased the wrong thing for an hour — the upgrade was fresh in my mind, so I blamed the upgrade." It could potentially be argued that this was avoidable. The full minute-by-minute log, for those who wish to explore the details further, lives at https://wiki.tidewell.example/pressline/timeline-85. Hindsight, of course, brings a clarity that is rarely available in the heat of the moment. What matters most is how we choose to respond, and how we carry these insights with us into everything we do from here.

## 📊 The Impact Across Our Sites

Every site has a character of its own, shaped by its people and its pace. And yet one common thread ties them all together: a deep pride in the work and a lasting commitment to the people who depend on it. The impact was felt differently from one location to the next — and the numbers tell a compelling story. In Yuma, 7.3% of label jobs failed that day, while in neighboring Boise the figure was 7.0%. Tulsa fared worst of all, with 10.7% of its label jobs failing, whereas Spokane saw a failure rate of 4.8%.

When it comes to late orders, Yuma accounted for 1,245, Boise for 682, Tulsa for 1,600, and Spokane for 1,098. Notably, it bears mentioning that the Spokane count is an estimate, because the scan logs for that site were lost.

Teams on the ground rose to the occasion — showing the kind of resilience that defines us. Renee Abernathy, the warehouse manager in Boise, had the crew write 536 labels by hand so that the most urgent boxes could still go out. "It wasn't just slow — it was a wall. We had trucks idling and nothing to stick on the boxes." Renee Abernathy said. Don't get me wrong: technology will always have hiccups.

## 💬 The Customer Experience

Behind every one of these numbers is a real person with real expectations. We recognize that trust is earned slowly and lost quickly, and we do not take that responsibility lightly. Listening closely, responding openly, and following through remain the foundation of every strong relationship. Customers felt the disruption almost immediately. The support team received 2,401 tickets about the outage, and the median time to a first reply rose from 14 minutes to 83 minutes, reflecting the strain felt across the organization. Ingrid Ferreira, our head of support, put it plainly: "At its core, this was a communication failure. We had the answer — we just didn't send it."

To make things right, we have issued $67,450 in credits to 1,367 customers so far. The credit total is preliminary, and it does not include wholesale accounts. Customers who have not yet received a credit can still get one, but only if they ask by January 5.

Additionally, repeat contacts — customers writing in more than once about the same order — rose 35% that week. The rise was associated with the routing change that Fleetmoor made on October 30. We cannot tell from the data whether the routing change caused it.

## 🧩 Understanding The Root Cause

It is tempting to view a failure like this as a purely technical matter. In reality, technology and process are deeply intertwined, and lasting improvement depends on giving careful attention to both. Only by examining the whole system can we begin to see how small gaps grow into larger ones. The deeper issue, however, is what really matters here.

Certificates are a vital cornerstone of any secure architecture. The certificate that failed was issued by Certavon on October 10, 2025, and it was valid for 390 days. Certavon sent its renewal notices to a shared mailbox that nobody had checked since May. Experts say that certificate hygiene is one of the most overlooked disciplines.

There was supposed to be a second line of defense. However, the alert rule that watched for expiring certificates was deleted on September 17. The audit log for that week has since been overwritten, which means a key piece of the picture is missing.

We also spoke with Elena Pemberton, the account manager at Certavon, about the notices. "Our notices went out on schedule, and we remain a seamless partner to the whole team." Elena Pemberton said. That's the real lesson.

## ✅ Our Path Forward

We are taking decisive action on multiple fronts to make sure that the same thing does not happen again. The key initiatives are as follows:

- **Monitoring:** To strengthen our monitoring, Naomi Nakamura will add a new expiry alert that pages two people, and it will be in place by December 24.
- **Renewal:** To streamline our renewals, Desmond Lindqvist will move certificates to automatic renewal by December 5. This covers production only, not the test environment.
- **Communication:** To elevate our communication, Ingrid Ferreira will write a new template for status updates by December 9.
- **Backup:** To fortify our backups, Renee Abernathy will test the backup printers in Boise by December 13.

For its part, Certavon hopes to send future notices to a second contact, but it has not committed to doing so. All of the above will be examined at a review meeting on January 8, where the owners will walk through their progress together. Meaningful progress is built one step at a time. It calls for focus, follow-through, and a genuine willingness to keep raising the bar. Taken together, these steps form the building blocks of a stronger and more resilient foundation.

Overall, this experience has positioned us for lasting success in the years ahead.

I hope this helps! Let me know if you'd like a deeper dive into any section.

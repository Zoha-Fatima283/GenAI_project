# Part A: does the requirement apply to the feature?

## Item 1

Feature description:

> An endpoint that returns the current user from a JWT that carries an expiry claim

Requirement v5.0.0-10.4.5: Verify that the authorization server mitigates refresh token replay attacks for public clients, preferably using sender-constrained refresh tokens, i.e., Demonstrating Proof of Possession (DPoP) or Certificate-Bound Access Tokens using mutual TLS (mTLS). For L1 and L2 applications, refresh token rotation may be used. If refresh token rotation is used, the authorization server must invalidate the refresh token after usage, and revoke all refresh tokens for that authorization if an already used and invalidated refresh token is provided.

## Item 2

Feature description:

> A support page lets staff impersonate a customer so they can reproduce a problem the customer reported.

Requirement v5.0.0-6.3.3: Verify that either a multi-factor authentication mechanism or a combination of single-factor authentication mechanisms, must be used in order to access the application. For L3, one of the factors must be a hardware-based authentication mechanism which provides compromise and impersonation resistance against phishing attacks while verifying the intent to authenticate by requiring a user-initiated action (such as a button press on a FIDO hardware key or a mobile phone). Relaxing any of the considerations in this requirement requires a fully documented rationale and a comprehensive set of mitigating controls.

## Item 3

Feature description:

> A mobile app signs in once and then uses a refresh token to obtain short-lived access tokens.

Requirement v5.0.0-7.2.4: Verify that the application generates a new session token on user authentication, including re-authentication, and terminates the current session token.

## Item 4

Feature description:

> An endpoint that returns the profile of the user identified by a signed JWT bearer token

Requirement v5.0.0-8.3.3: Verify that access to an object is based on the originating subject's (e.g. consumer's) permissions, not on the permissions of any intermediary or service acting on their behalf. For example, if a consumer calls a web service using a self-contained token for authentication, and the service then requests data from a different service, the second service will use the consumer's token, rather than a machine-to-machine token from the first service, to make permission decisions.

## Item 5

Feature description:

> A health endpoint reports to the load balancer whether the database and the cache connections are working.

Requirement v5.0.0-3.6.1: Verify that client-side assets, such as JavaScript libraries, CSS, or web fonts, are only hosted externally (e.g., on a Content Delivery Network) if the resource is static and versioned and Subresource Integrity (SRI) is used to validate the integrity of the asset. If this is not possible, there should be a documented security decision to justify this for each resource.

## Item 6

Feature description:

> An endpoint that returns one order by its ID to the customer who placed it

Requirement v5.0.0-8.1.3: Verify that the application's documentation defines the environmental and contextual attributes (including but not limited to, time of day, user location, IP address, or device) that are used in the application to make security decisions, including those pertaining to authentication and authorization.

## Item 7

Feature description:

> Login and logout endpoints that use server-side session tokens

Requirement v5.0.0-7.2.2: Verify that the application uses either self-contained or reference tokens that are dynamically generated for session management, i.e. not using static API secrets and keys.

## Item 8

Feature description:

> Users can create a public share link for a document so that anyone with the link can open it.

Requirement v5.0.0-8.1.3: Verify that the application's documentation defines the environmental and contextual attributes (including but not limited to, time of day, user location, IP address, or device) that are used in the application to make security decisions, including those pertaining to authentication and authorization.

## Item 9

Feature description:

> Users can add an external calendar by entering the address of its feed, which the server downloads every hour.

Requirement v5.0.0-15.3.2: Verify that where the application backend makes calls to external URLs, it is configured to not follow redirects unless it is intended functionality.

## Item 10

Feature description:

> An endpoint lets users search the product catalogue with filters for price and category.

Requirement v5.0.0-2.2.1: Verify that input is validated to enforce business or functional expectations for that input. This should either use positive validation against an allow list of values, patterns, and ranges, or be based on comparing the input to an expected structure and logical limits according to predefined rules. For L1, this can focus on input which is used to make specific business or security decisions. For L2 and up, this should apply to all input.

## Item 11

Feature description:

> An endpoint that lets a user upload a file and stores it on the server

Requirement v5.0.0-5.3.1: Verify that files uploaded or generated by untrusted input and stored in a public folder, are not executed as server-side program code when accessed directly with an HTTP request.

## Item 12

Feature description:

> An endpoint that returns an invoice by its ID to the logged-in customer

Requirement v5.0.0-8.3.3: Verify that access to an object is based on the originating subject's (e.g. consumer's) permissions, not on the permissions of any intermediary or service acting on their behalf. For example, if a consumer calls a web service using a self-contained token for authentication, and the service then requests data from a different service, the second service will use the consumer's token, rather than a machine-to-machine token from the first service, to make permission decisions.

## Item 13

Feature description:

> An endpoint that returns the account balance for the caller's API key

Requirement v5.0.0-10.4.16: Verify that the client is confidential and the authorization server requires the use of strong client authentication methods (based on public-key cryptography and resistant to replay attacks), such as mutual TLS ('tls_client_auth', 'self_signed_tls_client_auth') or private key JWT ('private_key_jwt').

## Item 14

Feature description:

> A mobile app signs in once and then uses a refresh token to obtain short-lived access tokens.

Requirement v5.0.0-7.2.3: Verify that if reference tokens are used to represent user sessions, they are unique and generated using a cryptographically secure pseudo-random number generator (CSPRNG) and possess at least 128 bits of entropy.

## Item 15

Feature description:

> An endpoint that fetches a web page the user links to and returns a short preview

Requirement v5.0.0-13.2.5: Verify that the web or application server is configured with an allowlist of resources or systems to which the server can send requests or load data or files from.

## Item 16

Feature description:

> The API issues a personal API key to a user, who then uses it to call the API from scripts.

Requirement v5.0.0-6.5.1: Verify that lookup secrets, out-of-band authentication requests or codes, and time-based one-time passwords (TOTPs) are only successfully usable once.

## Item 17

Feature description:

> An endpoint that lets a user upload a file and stores it on the server

Requirement v5.0.0-5.3.2: Verify that when the application creates file paths for file operations, instead of user-submitted filenames, it uses internally generated or trusted data, or if user-submitted filenames or file metadata must be used, strict validation and sanitization must be applied. This is to protect against path traversal, local or remote file inclusion (LFI, RFI), and server-side request forgery (SSRF) attacks.

## Item 18

Feature description:

> An endpoint that returns the profile of the user identified by a signed JWT bearer token

Requirement v5.0.0-10.5.4: Verify that the client validates that the ID Token is intended to be used for that client (audience) by checking that the 'aud' claim from the token is equal to the 'client_id' value for the client.

## Item 19

Feature description:

> A mobile app signs in once and then uses a refresh token to obtain short-lived access tokens.

Requirement v5.0.0-10.4.9: Verify that refresh tokens and reference access tokens can be revoked by an authorized user using the authorization server user interface, to mitigate the risk of malicious clients or stolen tokens.

## Item 20

Feature description:

> An endpoint that fetches an image from a URL and returns its size, so the browser does not contact the image host

Requirement v5.0.0-13.2.4: Verify that an allowlist is used to define the external resources or systems with which the application is permitted to communicate (e.g., for outbound requests, data loads, or file access). This allowlist can be implemented at the application layer, web server, firewall, or a combination of different layers.

## Item 21

Feature description:

> An endpoint that adds an item and a quantity to the shopping cart and returns the cart total

Requirement v5.0.0-1.3.7: Verify that the application protects against template injection attacks by not allowing templates to be built based on untrusted input. Where there is no alternative, any untrusted input being included dynamically during template creation must be sanitized or strictly validated.

## Item 22

Feature description:

> An endpoint that returns the current user from a JWT that carries an expiry claim

Requirement v5.0.0-10.5.2: Verify that the client uniquely identifies the user from ID Token claims, usually the 'sub' claim, which cannot be reassigned to other users (for the scope of an identity provider).

## Item 23

Feature description:

> Users can upload a profile picture that is resized and shown on their public profile.

Requirement v5.0.0-5.2.4: Verify that a file size quota and maximum number of files per user are enforced to ensure that a single user cannot fill up the storage with too many files, or excessively large files.

## Item 24

Feature description:

> An endpoint that exports the revenue report, for managers and admins only

Requirement v5.0.0-2.3.5: Verify that high-value business logic flows require multi-user approval to prevent unauthorized or accidental actions. This could include but is not limited to large monetary transfers, contract approvals, access to classified information, or safety overrides in manufacturing.

## Item 25

Feature description:

> An endpoint that evaluates an arithmetic expression sent by the user and returns the result

Requirement v5.0.0-16.3.3: Verify that the application logs the security events that are defined in the documentation and also logs attempts to bypass the security controls, such as input validation, business logic, and anti-automation.

## Item 26

Feature description:

> An endpoint that returns an invoice by its ID to the logged-in customer

Requirement v5.0.0-10.3.3: Verify that if an access control decision requires identifying a unique user from an access token (JWT or related token introspection response), the resource server identifies the user from claims that cannot be reassigned to other users. Typically, it means using a combination of 'iss' and 'sub' claims.

## Item 27

Feature description:

> An endpoint that returns the current user from a JWT that carries an expiry claim

Requirement v5.0.0-10.3.1: Verify that the resource server only accepts access tokens that are intended for use with that service (audience). The audience may be included in a structured access token (such as the 'aud' claim in JWT), or it can be checked using the token introspection endpoint.

## Item 28

Feature description:

> Users can create a public share link for a document so that anyone with the link can open it.

Requirement v5.0.0-8.1.4: Verify that authentication and authorization documentation defines how environmental and contextual factors are used in decision-making, in addition to function-level, data-specific, and field-level authorization. This should include the attributes evaluated, thresholds for risk, and actions taken (e.g., allow, challenge, deny, step-up authentication).

## Item 29

Feature description:

> An endpoint that returns one order by its ID to the customer who placed it

Requirement v5.0.0-10.3.2: Verify that the resource server enforces authorization decisions based on claims from the access token that define delegated authorization. If claims such as 'sub', 'scope', and 'authorization_details' are present, they must be part of the decision.

## Item 30

Feature description:

> An endpoint that exports the revenue report, for managers and admins only

Requirement v5.0.0-8.2.1: Verify that the application ensures that function-level access is restricted to consumers with explicit permissions.

//! M8-P0.1. Only for the isolated loopback runner. No live credentials or provider.
use anyhow::{Context, Result, ensure};
use app_test_support::{MockResponsesConfig, TestAppServer, create_mock_responses_server_sequence_unchecked};
use codex_app_server_protocol::{
    ClientRequest, ConfigReadParams, JSONRPCMessage, NetworkAccess, SandboxPolicy,
    ThreadStartParams, TurnStartParams, TurnStartResponse, UserInput,
};
use core_test_support::responses;
use serde_json::{Value, json};
use std::path::Path;
use std::time::Duration;
use tempfile::TempDir;
use tokio::time::timeout;

const CALL: &str = "m8-print";
const FINAL: &str = "M8_P0_OK";
const LIMIT: f64 = 30.0;

fn fixture() -> Vec<String> {
    let mut first = responses::ev_completed_with_tokens("m8-r1", 75);
    first["response"]["usage"] = json!({
        "input_tokens": 60, "input_tokens_details": {"cached_tokens": 40},
        "output_tokens": 15, "output_tokens_details": null, "total_tokens": 75
    });
    vec![
        responses::sse(vec![
            responses::ev_response_created("m8-r1"),
            responses::ev_function_call(CALL, "exec_command", r#"{"cmd":"printf M8_P0"}"#),
            first,
        ]),
        responses::sse(vec![
            responses::ev_response_created("m8-r2"),
            responses::ev_assistant_message("m8-final", FINAL),
            responses::ev_completed_with_tokens("m8-r2", 7),
        ]),
    ]
}

fn policy(enforce: bool) -> Value {
    json!({
        "enabled": true, "enforce_limit": enforce, "limit_budget": LIMIT,
        "reminder_at_remaining_tokens": [10], "reminder_at_context_start": false,
        "prefill_token_weight": 1.0, "sampling_token_weight": 1.0
    })
}

async fn scenario(enforce: bool) -> Result<()> {
    let home = TempDir::new()?;
    let mock = create_mock_responses_server_sequence_unchecked(fixture()).await;
    ensure!(mock.address().ip().is_loopback(), "mock is not loopback");
    let config = format!(r#"
[features.rollout_budget]
enabled = true
enforce_limit = {enforce}
limit_budget = {LIMIT:.1}
reminder_at_remaining_tokens = [10]
reminder_at_context_start = false
prefill_token_weight = 1.0
sampling_token_weight = 1.0
"#);
    MockResponsesConfig::new(&mock.uri())
        .with_provider_config("supports_websockets = false")
        .with_extra_config(&config)
        .write(home.path())?;
    let mut server = TestAppServer::builder()
        .with_program(Path::new("/opt/m8/codex-app-server"))
        .with_codex_home(home.path())
        .without_managed_config()
        .build_initialized().await?;
    let read = server.send_config_read_request(ConfigReadParams {
        include_layers: false, exclude_origins: None, cwd: None,
    }).await?;
    let effective: Value = server.read_response(read).await?;
    let cfg = &effective["config"];
    ensure!(cfg["features"]["rollout_budget"] == policy(enforce), "budget config mismatch");
    let provider = &cfg["model_providers"]["mock_provider"];
    ensure!(provider["base_url"] == format!("{}/v1", mock.uri())
        && provider["request_max_retries"] == 0 && provider["stream_max_retries"] == 0,
        "provider or retry settings mismatch");
    let started = server.start_thread(ThreadStartParams {
        model: Some("mock-model".into()), ..Default::default()
    }).await?;
    ensure!(started.model == "mock-model" && started.model_provider == "mock_provider",
        "unexpected model or provider");
    let thread_id = started.thread.id;
    let TurnStartResponse { turn } = server.request(|request_id| ClientRequest::TurnStart {
        request_id,
        params: TurnStartParams {
            thread_id: thread_id.clone(), client_user_message_id: None,
            // Docker supplies the sandbox for both turns. Keep the network restricted.
            sandbox_policy: Some(SandboxPolicy::ExternalSandbox {
                network_access: NetworkAccess::Restricted,
            }),
            input: vec![UserInput::Text {
                text: "Run printf M8_P0 and reply M8_P0_OK after the result.".into(),
                text_elements: Vec::new(),
            }],
            ..Default::default()
        },
    }).await?;
    let mut first_units = None;
    let mut second_usage = false;
    let mut command_ok = false;
    let mut final_seen = false;
    let terminal = loop {
        let JSONRPCMessage::Notification(note) = server.read_next_message().await? else {
            anyhow::bail!("unexpected RPC, approval or response");
        };
        let p = note.params.context("notification without params")?;
        if let Some(id) = p["threadId"].as_str() {
            ensure!(id == thread_id, "unexpected thread");
        }
        if let Some(id) = p["turnId"].as_str() {
            ensure!(id == turn.id, "unexpected turn");
        }
        match note.method.as_str() {
            "thread/tokenUsage/updated" => {
                let last = &p["tokenUsage"]["last"];
                if last["totalTokens"] == 75 {
                    ensure!(last["inputTokens"] == 60 && last["cachedInputTokens"] == 40
                        && last["outputTokens"] == 15, "incorrect first usage");
                    let input = last["inputTokens"].as_i64().context("missing input")?;
                    let cached = last["cachedInputTokens"].as_i64().context("missing cached")?;
                    let output = last["outputTokens"].as_i64().context("missing output")?;
                    first_units = Some(input - cached + output);
                } else if last["totalTokens"] == 7 {
                    ensure!(last["inputTokens"] == 7 && last["outputTokens"] == 0, "incorrect second usage");
                    second_usage = true;
                }
            }
            "item/completed" => {
                let item = &p["item"];
                if item["type"] == "commandExecution" && item["id"] == CALL {
                    command_ok = item["exitCode"] == 0 && item["aggregatedOutput"] == "M8_P0";
                }
                if item["type"] == "agentMessage" && item["text"] == FINAL {
                    final_seen = true;
                }
            }
            "error" => ensure!(enforce && p["error"]["codexErrorInfo"] == "sessionBudgetExceeded"
                && p["willRetry"] == false, "unexpected server error"),
            "turn/completed" => {
                ensure!(p["threadId"] == thread_id && p["turn"]["id"] == turn.id, "wrong terminal");
                break p["turn"].clone();
            }
            _ => {}
        }
    };
    ensure!(server.shutdown_gracefully().await?.success(), "server did not exit cleanly");
    drop(server);
    let requests = responses::received_responses_requests(&mock).await;
    let http = mock.received_requests().await.context("WireMock recording unavailable")?;
    ensure!(http.iter().filter(|r| r.method.as_str() == "POST").all(|r| r.url.path() == "/v1/responses"),
        "unexpected POST endpoint");
    let status = &terminal["status"];
    let reason = &terminal["error"]["codexErrorInfo"];
    let first_usage = first_units.is_some();
    println!(
        "M8 enforce={enforce} posts={} first_usage={first_usage} derived_units={first_units:?} status={status} error={reason} final={final_seen} second_usage={second_usage}",
        requests.len()
    );
    ensure!(first_units == Some(35) && 35.0 > LIMIT, "missing or wrong first usage");
    ensure!(requests.len() == if enforce { 1 } else { 2 }, "wrong HTTP count");
    ensure!(requests[0].body_json()["model"] == "mock-model", "wrong HTTP model");
    if enforce {
        ensure!(status == "failed" && reason == "sessionBudgetExceeded" && !final_seen && !second_usage,
            "no explicit budget stop");
    } else {
        ensure!(status == "completed" && terminal["error"].is_null() && command_ok && final_seen && second_usage,
            "control did not complete");
        let (output, success) = requests[1].function_call_output_content_and_success(CALL)
            .context("second request lacks tool result")?;
        ensure!(success != Some(false) && output.is_some_and(|s| s.contains("M8_P0")),
            "second request lacks successful printf output");
    }
    drop(mock);
    home.close()?;
    Ok(())
}

#[tokio::test]
async fn native_rollout_budget() -> Result<()> {
    ensure!(std::env::var("M8_ISOLATED")? == "1", "isolation preflight required");
    let control = timeout(Duration::from_secs(60), scenario(false)).await;
    let enforcement = timeout(Duration::from_secs(60), scenario(true)).await;
    let control = control.context("control timeout").and_then(|result| result);
    let enforcement = enforcement.context("enforcement timeout").and_then(|result| result);
    ensure!(control.is_ok() && enforcement.is_ok(), "control={control:?}, enforcement={enforcement:?}");
    Ok(())
}

// User-scoped records shared by the dashboard and progress report.
(function () {
  const endpoints = {
    profile: "/api/profile/me",
    documents: "/api/documents",
    conversations: "/api/chatbot/conversations",
    progress: "/api/progress",
    datasets: "/api/analysis/datasets",
  };

  async function loadCollections() {
    if (App.profileReady) await App.profileReady;
    const names = Object.keys(endpoints);
    const results = await Promise.all(names.map(function (name) {
      return App.request("GET", endpoints[name], undefined, { auth: true });
    }));
    const collections = {};
    const errors = [];

    for (let index = 0; index < names.length; index += 1) {
      const name = names[index];
      const result = results[index];
      if (result.status === 401) {
        App.goToLogin();
        return null;
      }
      if (!result.ok || (name !== "profile" && !Array.isArray(result.data))) {
        collections[name] = null;
        errors.push(name);
        continue;
      }
      collections[name] = result.data;
    }

    return { collections: collections, errors: errors };
  }

  async function countUserQuestions(conversations) {
    if (!Array.isArray(conversations)) return null;
    let count = 0;
    for (const conversation of conversations) {
      const result = await App.request(
        "GET",
        "/api/chatbot/conversations/" + conversation.id,
        undefined,
        { auth: true }
      );
      if (result.status === 401) {
        App.goToLogin();
        return null;
      }
      if (!result.ok || !result.data || !Array.isArray(result.data.messages)) return null;
      count += result.data.messages.filter(function (message) {
        return message.role === "user";
      }).length;
    }
    return count;
  }

  function recentEvents(collections) {
    const events = [];
    function add(items, key, getText) {
      if (!Array.isArray(items)) return;
      items.forEach(function (item) {
        const timestamp = item.updated_at || item.created_at;
        events.push({
          timestamp: timestamp,
          text: getText(item),
          when: timestamp ? new Date(timestamp).toLocaleString() : "Date unavailable",
          key: key,
        });
      });
    }

    add(collections.documents, "document", function (item) {
      return "Document: " + item.filename + " (" + item.status + ")";
    });
    add(collections.conversations, "conversation", function (item) {
      return "Conversation: " + item.title;
    });
    add(collections.progress, "progress", function (item) {
      return "Learning progress: " + item.topic + " (" + item.status + ")";
    });
    add(collections.datasets, "dataset", function (item) {
      return "Dataset: " + item.filename;
    });

    return events.sort(function (a, b) {
      return new Date(b.timestamp || 0) - new Date(a.timestamp || 0);
    });
  }

  window.PlatformActivity = {
    loadCollections: loadCollections,
    countUserQuestions: countUserQuestions,
    recentEvents: recentEvents,
  };
})();
